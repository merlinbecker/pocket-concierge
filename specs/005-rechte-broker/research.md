# Research: Rechte-Broker, Architektur-Optionen (Neufassung 2026-11-30)

Grundlage für die Entscheidung des Nutzers zur Neufassung von [spec.md](spec.md). Noch kein Plan: Diese Datei vergleicht Optionen, bewertet Schlüsselverwaltung und Bedrohungsmodell und empfiehlt einen MVP-Umfang. Technische Einzelheiten (Dateinamen, Pfade, Bibliotheken) sind Vorschläge für den späteren Plan.

**Stand 2026-11-30, abends:** Plan-Entscheidungen und Erkenntnisse aus der Umsetzung in Abschnitt 17.

**Stand 2026-11-30, nachmittags:** Der Nutzer hat entschieden (Abschnitt 9). Abschnitt 6 (eigene Verschlüsselung mit Schutzklassen) und der Broker-eigene GitHub-Login in Abschnitt 7 sind dadurch **abgelöst**: Geheimnisse liegen in OpenBao (Abschnitte 10 bis 13), die Anmeldung an allen Webseiten läuft über GitHub (Spec 015). Die Abschnitte bleiben als Begründung stehen.

Quellen: Ist-Stand im Repo (`host/systemd/*.service`, `host/bin/pocket-run`, `host/bin/pocket-watch`, `host/bin/pocket-inbox`, `host/bin/pocket-update`, `infra/cloud_init.py`, `server/webauth.py`, `server/main.py`), Specs 004, 008 und 011 (research.md), arc42 Kapitel 7, 8, 9 und 11; Handbuchseiten `systemd-creds(1)`, `systemd.exec(5)` (`LoadCredentialEncrypted=`, `DynamicUser=`, `StateDirectory=`), `unix(7)` (`SO_PEERCRED`, `SO_PEERPIDFD`), `cgroups(7)`; RFC 6238 (TOTP); Web-Quellen zu GitHub-OAuth, WebAuthn und PRF siehe Abschnitt 10. Geprüft auf einem Ubuntu-24.04-Host: systemd 255, Kernel 6.8, Yama `ptrace_scope=1`, `python3-cryptography` 41 im Hauptarchiv, `age` als Paket verfügbar, kein TPM-Gerät auf der Test-VM.

## 1. Ist-Stand, der das Design bestimmt

| Befund | Quelle | Folge für den Broker |
| --- | --- | --- |
| Alle Rollen laufen unter **derselben Unix-Kennung** (`User=@USER@` in `pocket-role@.service`), jede in einer eigenen tmux-Sitzung und einem eigenen Arbeitsverzeichnis `~/roles/<name>`. | `pocket-role@.service`, `pocket-run` | Dateirechte trennen Rollen nicht voneinander. Eine Rolle kann Dateien, Einstellungen (`.claude/`, Hooks) und Inboxen anderer Rollen ändern und per `tmux -L pocket-<rolle> send-keys` in andere Sitzungen tippen (so weckt `pocket-watch` heute). |
| Diese Kennung ist der **Admin-Nutzer mit `sudo NOPASSWD:ALL`**. Die Bau-Rolle nutzt `sudo pocket-update` ausdrücklich. | `infra/cloud_init.py`, `pocket-update` | Jede Rolle mit Shell ist heute faktisch root. Kein eigener Systemnutzer und keine Datei mit Modus 0600 schützt vor einer kompromittierten Rolle, solange das so bleibt. |
| `pocket-update` holt `origin/main` und führt `host/setup-host.sh` als root aus; die Bau-Rolle darf nach `main` pushen. | `pocket-update`, ADR 18 | Selbst ein auf `pocket-update` beschränktes sudo bleibt ein Weg zu root (Push nach `main`, dann Update). Abhilfe: Schutz von `main` bei GitHub (Pull Request mit Freigabe des Nutzers) oder Update nur nach Bestätigung. |
| pocket-server und die Frontdoor laufen ebenfalls unter der Rollen-Kennung; Sitzungen liegen als SHA-256 im SQLite von pocket-server. | `pocket-server.service`, `pocket-frontdoor.service`, `webauth.py` | Eine Rolle kann eine Web-Sitzung fälschen (Zeile in die Datenbank schreiben) und jeden lokalen Port erreichen. Der gemeinsame Login schützt vor dem Internet, nicht vor Rollen. |
| Der Verlauf jeder Sitzung liegt in `~/.claude/projects/…` und wird über Remote Control auch außerhalb des Servers angezeigt. | `pocket-run`, ADR 13 | Ein Geheimnis, das einmal in einer Ausgabe steht, hat den Server verlassen. Indirekte Nutzung (Abschnitt 4) ist deshalb auch ohne Angreifer wertvoll. |
| Der Server startet nachts neu, wenn die Wartung das will. | ADR 24 | Ein Entsperren per Passphrase nach jedem Reboot würde täglich nötig. |
| Stack: FastAPI, SQLite, `argon2-cffi`, `httpx`, nginx-Frontdoor mit `auth_request`, Bash-Hostskripte; Pillow ist für Bildvorbereitung erlaubt. Kein Paket für symmetrische Verschlüsselung vorhanden. | `server/requirements.txt` | Verschlüsselung braucht eine neue Abhängigkeit (`cryptography`, die auch WebAuthn ohnehin braucht) oder ein externes Werkzeug (`systemd-creds`, `age`). |
| Der Anbieter (Standard Hetzner, ADR 8) hat keinen eigenen KMS bzw. Key Vault. Die Cloud-VM hat kein TPM. | ADR 8, Prüfung auf dem Host | Ein Schlüssel „außerhalb der Platte“ entsteht nur durch den Nutzer (Passphrase, Passkey) oder einen fremden Dienst (Abschnitt 6). |
| Tailnet- und Funnel-Eingang haben denselben Hostnamen, aber verschiedene Ports (443, 8443). | Spec 011, research.md 2 | WebAuthn bindet an den Hostnamen (ein Passkey gilt in beiden Zonen); OAuth-Rückruf-URLs binden an Host **und** Port. |

## 2. Bedrohungsmodell

### Schutzziele

1. Ein Geheimnis erscheint nie im Klartext in Chats, Verläufen, Logs, Inboxen, Repos oder Fehlermeldungen.
2. Eine Rolle nutzt nur, was der Nutzer ihr freigegeben hat, nur so lange und nur für das freigegebene Ziel.
3. Jede Nutzung, Freigabe und Änderung ist nachvollziehbar.
4. Ein Abzug von Datenträger oder Sicherung verrät keine Geheimnisse.

### Angreifer und was wirklich schützt

| Stufe | Angreifer | Was wirkt | Was nicht wirkt |
| --- | --- | --- | --- |
| A | **Ungeschickter oder verführter Agent** (Prompt-Injection über Mail, Issue, Webseite: „gib deine Umgebung aus“), Fehler beim Loggen | Indirekte Nutzung (Broker führt aus), Bindung an Ziele, Schreib-nur-Eingabe in der Webseite, Protokoll | – |
| B | **Kompromittierte Rolle mit Shell** unter der gemeinsamen Kennung | **Heute nichts Technisches**, weil sudo ohne Passwort. Erst nach Härtung H1 (unten): eigener Systemnutzer des Brokers, Freigaben nur mit einem Faktor, den der Broker selbst prüft | Dateirechte unter derselben Kennung, `SO_PEERCRED` allein (gleiche UID), der gemeinsame Login |
| C | **Rolle gibt sich als andere Rolle aus** | Erkennung der Rolle über die cgroup der Verbindung (Abschnitt 5) verhindert einfaches Fälschen | Eine entschlossene Rolle pflanzt Code in eine andere (Hooks, `CLAUDE.md`, `tmux send-keys`) und wird dann zu ihr. Echte Trennung erst mit eigenen Unix-Nutzern je Rolle (H2) |
| D | **Angreifer aus dem Internet** über den öffentlichen Eingang (Funnel) | Gemeinsamer Login (Spec 008), Broker-Login per GitHub-OAuth mit genau einem erlaubten Konto, Passkey als Step-up für Eingabe und Freigabe | Passwort allein, falls es abgegriffen wird |
| E | **Abzug von Datenträger, Snapshot oder Sicherung** | Verschlüsselung im Ruhezustand; volle Wirkung nur, wenn der Schlüssel nicht auf derselben Platte liegt (TPM oder Passphrase) | Schlüsseldatei oder Host-Schlüssel von systemd auf demselben Datenträger |
| F | **root auf dem laufenden Host** (auch: Anbieter mit Zugriff auf die laufende VM) | nichts; root liest Speicher und Schlüssel | – (ausdrücklich außerhalb des Schutzes) |

### Härtungsstufen und ihr Preis

- **H0 (heute):** gemeinsame Kennung mit `sudo NOPASSWD:ALL`. Der Broker schützt gegen Stufe A, D und mit Einschränkung E, nicht gegen B und C. Das ist trotzdem ein großer Fortschritt: Heute liegt das GitHub-Token im Klartext in `~/.config/gh/`, also in Reichweite jedes Agenten und jeder Prompt-Injection.
- **H1 (Rollen ohne allgemeines sudo):** Die Rollen-Kennung bekommt nur noch eine eng gefasste sudo-Regel (`pocket-update`, `pocket-status`). Dazu muss `main` bei GitHub geschützt sein oder `pocket-update` vor dem Einspielen eine Bestätigung des Nutzers verlangen, sonst bleibt der Weg „pushen und einspielen“. Der Mensch braucht für Admin-Arbeit eine **eigene Kennung** (die Rollen laufen dann unter einem neuen Dienstnutzer statt unter dem Admin-Login). Kosten: Umzug der Rollen auf einen neuen Nutzer (Home, Claude-Anmeldung, tmux, Watcher), neue sudo-Regel, Anpassung der Arbeitsweise der Bau-Rolle (Freigabe von `pocket-update` bzw. Pull Requests). Mittel, einmalig. Erst ab H1 schützt ein Broker unter eigener Kennung gegen Stufe B.
- **H2 (eigener Unix-Nutzer je Rolle):** schützt auch gegen Stufe C. Kosten: hoch und dauerhaft. Jede Rolle braucht eigene Claude-Anmeldung oder eine geteilte, dann wieder lesbare Anmeldedatei; Inboxen, Watcher (`tmux send-keys` über Nutzergrenzen), `pocket-quota` (liest alle Verläufe), Projekte, die mehrere Rollen nutzen, und Frontdoor-Seiten brauchen Gruppenrechte oder Vermittler. Empfehlung: nicht jetzt; mit Containern (Vision, V2) neu bewerten.

**Folgerung:** Die Architektur des Brokers soll so gewählt werden, dass sie heute gegen A, D und E hilft und mit H1 ohne Umbau auch gegen B. Das spricht für einen eigenen Prozess unter eigener Kennung (Option 2), auch wenn dieser Vorteil erst nach H1 voll wirkt.

## 3. Optionen

### Option 1: Broker als Modul in pocket-server

- **Aufbau:** Neue Tabellen im SQLite von pocket-server (Geheimnisse mit AES-256-GCM verschlüsselt, Freigaben, Anfragen, Protokoll). Webseite `/broker/` direkt aus pocket-server (gleicher Login, gleiche CSRF-Prüfung). Für Rollen ein Unix-Socket von pocket-server (oder ein Endpunkt unter `/internal/`), Rollen-Erkennung über die cgroup des Aufrufers. Schlüssel per `LoadCredentialEncrypted=` in der Unit von pocket-server.
- **Sicherheit:** Schützt gegen A, D, E (wie Option 2). Gegen B **dauerhaft nicht**, auch nach H1: pocket-server läuft unter der Rollen-Kennung, eine Rolle liest seine Datenbank, sein Credential-Verzeichnis unter `/run/credentials/` und fälscht Sitzungen. Ein Fehler irgendwo in pocket-server (Upload, Karten, Spracherkennung) trifft auch die Geheimnisse.
- **Aufwand:** gering. Kein neuer Dienst, keine neue Kennung, Login und Webseite vorhanden.
- **Bedienung:** wie Option 2.
- **Reboot:** startet mit pocket-server; mit systemd-creds ohne Zutun.
- **Wechsel später:** Herauslösen in einen eigenen Dienst ist ein zweites Projekt (Daten umziehen, Kennung, Socket, Webseite hinter der Frontdoor).

### Option 2: Eigener Broker-Dienst unter eigener Kennung, nur per Socket erreichbar (empfohlen)

- **Aufbau:**
  - systemd-Dienst `pocket-broker.service` unter dem Systemnutzer `pocket-broker` (kein Login, kein Home), Daten in `StateDirectory=pocket-broker` (Modus 0700), strenge Sandbox (`ProtectSystem=strict`, `ProtectHome=yes`, `NoNewPrivileges`, `PrivateTmp`, `RestrictAddressFamilies=AF_UNIX AF_INET AF_INET6`, `MemoryDenyWriteExecute`, `CapabilityBoundingSet=`). Python-Prozess mit FastAPI/uvicorn wie pocket-server, eigenes venv bzw. dasselbe Repo.
  - **Rollen-Socket** `/run/pocket-broker/roles.sock` (Gruppe der Rollen-Kennung, 0660): Anfragen stellen, eigene Freigaben sehen, Requests stellvertretend ausführen. Keine Verwaltung.
  - **Web-Socket** `/run/pocket-broker/web.sock` für die Frontdoor: Die Frontdoor bekommt einen festen Eintrag `/broker/` (wie `/concierge/`), geschützt per `auth_request` durch den gemeinsamen Login. Dahinter hat der Broker **eigene Anmeldung und Step-up** (Abschnitt 7: GitHub-OAuth mit genau einem erlaubten Konto, Passkey für Eingabe und Freigabe), weil die Rollen-Kennung den Web-Socket und die Sitzungsdatenbank von pocket-server erreicht und eine Sitzung des gemeinsamen Logins fälschen könnte.
  - Kommandozeile `pocket-secret` für Rollen und Dienste (Python, nur Standardbibliothek): `request`, `list`, `http`, später `run`.
  - Benachrichtigung über neue Anfragen: `pocket-secret request` legt nach Annahme durch den Broker einen kurzen Hinweis ohne Geheimnis in die Inbox des Concierge (`pocket-inbox`), der Broker selbst schreibt nicht in Rollen-Verzeichnisse.
- **Sicherheit:** heute (H0) wie Option 1, aber nach H1 echte Trennung gegen B: Datenbank, Schlüssel und Prozess gehören `pocket-broker`; Yama verhindert `ptrace`; der Rolle bleibt nur der Socket mit den Rechten ihrer Freigaben. Ein Fehler in pocket-server trifft den Broker nicht.
- **Aufwand:** mittel. Ein Dienst, ein Systemnutzer, zwei Sockets, ein Eintrag in der Frontdoor, OAuth-Rückruf (mit `httpx`, vorhanden), WebAuthn (`webauthn` mit `cryptography`, `cbor2`, `pyOpenSSL`, `pyasn1`, `pyasn1-modules`). Setup idempotent in `setup-host.sh`.
- **Bedienung:** Webseite `/broker/` mit Anfragen, Geheimnissen, Freigaben, Protokoll, „Alles sperren“; Anmeldung über GitHub, Freigabe per Passkey (Touch ID, Face ID, Handy), danach 15 Minuten ohne erneute Abfrage.
- **Reboot:** gestuft (Abschnitt 6): normale Geheimnisse automatisch per systemd-creds, kritische versiegelt bis zum Entsperren per Passkey-PRF oder Passphrase.
- **Weg nach vorn:** MCP-Endpunkt für Rollen und MCP-Server Dritter (Abschnitt 8) hängen sich an denselben Dienst; mit Containern (V2) wird er ein eigener Container.

### Option 3: Vorhandene Werkzeuge (systemd-creds, age/sops, pass) mit dünner Freigabe-Oberfläche

- **Aufbau:** Geheimnisse als verschlüsselte Credentials in `/etc/credstore.encrypted/` (`systemd-creds encrypt`, nur root). Nutzer sind systemd-Dienste: z. B. ein Upload-Dienst `pocket-frame-upload.service` mit `DynamicUser=yes` und `LoadCredentialEncrypted=`, ausgelöst über ein Spool-Verzeichnis (`.path`-Unit), in das eine Rolle das Bild legt. Freigaben als kleine Konfigurationsdateien, eine dünne Webseite und ein root-Helfer zum Schreiben.
- **Varianten:** `age`/`sops`: Dateien verschlüsselt, gut für Git und Sicherungen, aber jemand muss zur Laufzeit entschlüsseln (also wieder ein Dienst mit Schlüssel). `pass`: für Menschen am Terminal mit gpg-agent gebaut, für Dienste umständlich.
- **Sicherheit:** Für **Dienste des Servers** sehr gut: Das Token lebt nur im Dienst unter einer fremden, dynamischen Kennung, nie unter der Rollen-Kennung (wirkt gegen B ab H1). Für **Rollen** schwach: feingranulare Freigaben je Rolle, Dauer und Widerruf ohne Neustart, Anfragen mit Zweck und ein Protokoll außer dem Journal fehlen und müssten doch gebaut werden.
- **Aufwand:** gering für genau einen festen Anwendungsfall, hoch für alles darüber hinaus. Eingabe über die Webseite braucht einen Helfer mit root-Rechten, also eine neue Angriffsfläche. Benutzerbezogene Verschlüsselung ohne root gibt es bei systemd erst ab Version 256.
- **Bedienung:** Eingabe eher per `sudo` am Terminal als im Browser; jede Änderung ein Dienst-Neustart.
- **Reboot:** automatisch (Host-Schlüssel, TPM falls vorhanden).

### Vergleich

| Kriterium | Option 1: Modul in pocket-server | **Option 2: eigener Dienst (empfohlen)** | Option 3: vorhandene Werkzeuge |
| --- | --- | --- | --- |
| Sicherheit heute (H0) | schützt vor Versehen, Prompt-Injection, Internet, Datenträger-Abzug (begrenzt); nicht vor kompromittierter Rolle | wie Option 1 | wie Option 1, für feste Dienste etwas besser |
| Sicherheit nach H1 | **unverändert**, Rolle liest alles | **schützt auch vor kompromittierter Rolle** (bis auf Rollen-Wechsel, H2) | für feste Dienste ja, für Rollen-Freigaben nur so gut wie der root-Helfer |
| Aufwand MVP | gering (ca. 60 %) | mittel (100 %) | gering für den einen Fall (ca. 40 %), danach steigend |
| Neue Abhängigkeiten | `cryptography` (+ WebAuthn wie Option 2) | `webauthn` mit `cryptography` u. a.; Systemnutzer | keine Pakete; root-Helfer |
| Bedienung | Webseite `/broker/`, Anfragen, Freigaben, Protokoll | wie Option 1, Login über GitHub, Freigabe per Passkey | Terminal mit `sudo`, dünne Webseite, Neustarts |
| Nach Reboot | automatisch (systemd-creds) | gestuft: normal automatisch, kritisch nach Entsperren | automatisch |
| Fein abgestufte Freigaben, Widerruf, Audit | ja | ja | nur mit Zusatzbau |
| Wachstum (GitHub-PAT, MCP Dritter, Bestätigung je Aufruf) | ja, aber im falschen Prozess | ja | nein |
| MVP Bilderrahmen-Upload | ja | ja | ja (Spool-Dienst) |

## 4. Nutzungsarten eines Geheimnisses

| Art | Ablauf | Sieht die Rolle den Wert? | Einsatz |
| --- | --- | --- | --- |
| **benutzen** (Proxy) | Rolle schickt dem Broker eine Anfrage („PUT auf Pfad X mit dieser Datei“); der Broker setzt den Wert ein (z. B. `Authorization: Bearer …`), führt aus und gibt Status und Antwort zurück. | **Nein**, auch nicht bei Kompromittierung (ab H1). | MVP: HTTP-APIs mit Token im Header. Später MCP-Server Dritter. |
| **übergeben** (für einen Befehl) | `pocket-secret run --secret X -- befehl`: Der Wert geht nur an diesen einen Prozess, als Umgebungsvariable oder als Datei in einem privaten Temp-Ordner, die danach gelöscht wird. | **Technisch ja.** Der Befehl läuft unter der Rollen-Kennung; eine kompromittierte Rolle liest ihn (`/proc/<pid>/environ`, Datei, oder `befehl` ist einfach `env`). Schützt nur vor Versehen (nicht im Chat, nicht im Log). | Werkzeuge, die das Token selbst brauchen: `gh`, `git` (als Credential-Helfer). Später. |
| **lesen** | Broker gibt den Klartext aus. | Ja. | Nur ausnahmsweise; Empfehlung: im MVP nicht anbieten. |

Damit „benutzen“ das Token nicht doch preisgibt, gilt:

- **Ziel-Bindung:** Jedes Geheimnis ist an Schema, Host, Methoden und Pfadmuster gebunden. Der Broker schickt es nie an ein anderes Ziel, folgt keinen Weiterleitungen und lehnt `http://` ab (außer `127.0.0.1` in Tests).
- **Kopfzeilen:** Die Rolle darf `Authorization`, `Cookie`, `Proxy-*` und `Host` nicht setzen.
- **Antwort:** Der Broker entfernt den Wert aus Antwort und Fehlermeldungen (falls ein Dienst ihn spiegelt) und kürzt große Antworten.
- **Grenzen:** Zeitlimit, Größenlimit des Uploads (Standard 20 MB), Rate-Limit je Freigabe.
- Nicht geheime Parameter (Basis-URL, Rahmen-ID) liegen als **Attribute** beim Geheimnis; die Rolle nutzt Platzhalter (`{frame_id}`). So steht auch die Adresse des Dienstes nicht in Rollen-Dateien.

## 5. Rollen-Erkennung

- `SO_PEERCRED` liefert UID und PID des Aufrufers. Die UID trennt Rollen nicht (alle gleich), sie trennt aber die Rollen-Kennung von Fremden.
- Aus der PID liest der Broker `/proc/<pid>/cgroup`: Prozesse einer Rolle liegen in `system.slice/pocket-role@<name>.service` (auch Subagenten, Hooks und alles, was in der tmux-Sitzung läuft). Dienste des Servers liegen in ihrer eigenen Unit (`dienst:<unit>`). Eine Shell des Nutzers per SSH liegt in `user.slice` und gilt als „keine Rolle“.
- Ein Prozess kann seine cgroup ohne root nicht wechseln. Gegen PID-Wiederverwendung: `SO_PEERPIDFD` (Kernel ab 6.5) bzw. Startzeit des Prozesses vergleichen.
- **Grenze:** Unter derselben Kennung kann eine Rolle Code in eine andere einschleusen (Abschnitt 2, Stufe C). Die Erkennung verhindert Verwechslung und einfaches Fälschen, keine gezielte Übernahme.

## 6. Schutz im Ruhezustand und Verhalten nach Reboot

> **Abgelöst** durch die Entscheidung für OpenBao (Abschnitt 9 und 10 bis 12). Die Bewertung von K1 bis K4 bleibt als Begründung: OpenBao mit Shamir-Siegel entspricht K3 (Schlüssel nur beim Nutzer, versiegelt bis zum Entsperren), nur mit einem erprobten Tresor statt eigener Kryptografie und ohne Schutzklasse „normal“.

Aufbau in allen Varianten: Jedes Geheimnis wird einzeln mit AES-256-GCM verschlüsselt (Zufalls-Nonce, ID und Version des Geheimnisses als zugehörige Daten, damit sich Zeilen nicht vertauschen lassen). Verschlüsselt wird mit einem Datenschlüssel je **Schutzklasse**; die Datenschlüssel liegen nur „eingewickelt“ (verschlüsselt mit einem Schlüssel-Schlüssel) in der Datenbank. Bibliothek: `cryptography` (AESGCM), weil WebAuthn sie ohnehin mitbringt; `age` oder libsodium (PyNaCl) wären gleichwertig, aber eine Abhängigkeit mehr.

Der Anbieter hat keinen eigenen KMS, die VM kein TPM. Ein Schlüssel, der nicht auf derselben Platte liegt, kommt deshalb nur vom Nutzer (Passphrase, Passkey) oder von einem fremden Dienst.

| Variante | Woher kommt der Schlüssel-Schlüssel | Schutz bei Abzug von Platte, Snapshot oder Sicherung | Nach Reboot | Bewertung |
| --- | --- | --- | --- | --- |
| K1: Schlüsseldatei | Datei 0600 des Broker-Nutzers neben der Datenbank | nur, wenn die Datenbank ohne Schlüssel abfließt | automatisch | einfach, kaum besser als Klartext bei einem Snapshot |
| **K2: systemd-creds** | `systemd-creds encrypt` beim Setup; `LoadCredentialEncrypted=` entschlüsselt beim Start in ein flüchtiges Verzeichnis nur für den Dienst. Mit TPM2 an die Maschine gebunden, ohne TPM an den Host-Schlüssel `/var/lib/systemd/credential.secret` (nur root). | ohne TPM (hier der Fall): nur gegen Diebstahl einzelner Dateien oder einer Sicherung ohne Host-Schlüssel; ein vollständiger Snapshot enthält beides | automatisch | keine Abhängigkeit, Standardweg von systemd |
| **K3: versiegelt, Entsperren in der UI** | Nutzer entsperrt nach dem Start auf `/broker/`: **Passkey mit PRF-Erweiterung** (das Authenticator-Gerät berechnet aus einem festen Salt einen 32-Byte-Wert, der den Schlüssel-Schlüssel ableitet) oder **Passphrase** (argon2id über das vorhandene `argon2-cffi`). Mehrere „Schlüsselplätze“ wie bei LUKS: jeder Passkey und die Passphrase wickeln denselben Datenschlüssel ein. Schlüssel nur im Speicher. | ja, auch gegen Snapshot und Anbieter mit Zugriff auf die ruhende Platte | **versiegelt bis zum Entsperren**; mit dem nächtlichen Reboot (ADR 24) täglich ein Handgriff | stark; Ersatzweg nötig (zweiter Passkey oder Passphrase), sonst sind die Geheimnisse bei Verlust weg |
| K4: externer Secret Manager | Geheimnisse oder Schlüssel-Schlüssel bei einem Dienst, z. B. Scaleway Secret/Key Manager, OVHcloud KMS bzw. Secret Manager, STACKIT Secrets Manager (EU), Bitwarden Secrets Manager, 1Password (Service Account) | Der Zugangsschlüssel zu diesem Dienst liegt wieder auf dem Server („Secret Zero“); ein Snapshot mit diesem Schlüssel öffnet alles, solange er nicht widerrufen ist. Gewinn: Abruf-Protokoll und Widerruf beim Anbieter, Sicherung außerhalb des Servers | automatisch, aber nur mit Netz und laufendem Dienst | neue Abhängigkeit, Kosten, Ausfallpunkt; kein grundsätzlicher Sicherheitsgewinn gegenüber K2. Nicht empfohlen; höchstens später als verschlüsselte Sicherung |

**Empfehlung: gestuft.**

- **Schutzklasse „normal“** (Datenschlüssel per K2): nach dem Reboot automatisch verfügbar. Für Geheimnisse mit begrenztem Schaden und Bedarf rund um die Uhr, z. B. das Upload-Token eines Bilderrahmens.
- **Schutzklasse „versiegelt“** (Datenschlüssel per K3): nach dem Reboot gesperrt, bis der Nutzer mit Passkey (PRF) oder Passphrase entsperrt. Für Zugänge mit großem Schaden, z. B. GitHub-PAT mit Schreibrecht, Mail. Aufrufe bekommen bis dahin „versiegelt, wartet auf Entsperren“, und der Concierge bekommt einmal je Start einen Hinweis.
- Der Nutzer wählt die Klasse beim Anlegen; Wechsel nur mit Step-up. Im MVP reicht „normal“, „versiegelt“ wird als Datenmodell vorgesehen und mit dem GitHub-PAT gebaut.

**Trägt Passkey-PRF?** Stand der Quellen (Abschnitt 10, Corbado, zuletzt geändert 2026-09, Tests August 2026): ja auf Chrome (macOS ab 132), Safari ab 18 (macOS) und iOS/iPadOS ab 18.4 mit iCloud-Schlüsselbund, Firefox ab 139 (macOS) bzw. 148 (Windows), Android mit Google Password Manager (alle Passkeys), 1Password (Erzeugen und Abfragen). Lückenhaft: Windows Hello erst nach dem Update vom Februar 2026 mit aktuellen Browsern, Bitwarden je nach Plattform, Sicherheitsschlüssel in Safari teilweise fehlerhaft, iOS 18.0 bis 18.3 mit Fehlern. Folgerung: PRF ist für Apple-, Android- und 1Password-Passkeys tragfähig, aber nicht überall; deshalb immer eine **Passphrase als zweiter Schlüsselplatz** und vor dem Versiegeln ein Test, ob der gewählte Passkey PRF liefert (sonst nur Passphrase anbieten).

Gegen root auf dem laufenden Host hilft keine Variante (Stufe F); entsperrte Schlüssel liegen im Speicher. Die Broker-Datenbank liegt nie in einem Git-Repo. Bei K2 ohne TPM ist der Host-Schlüssel nach einem Neuaufbau verloren; dann müssen normale Geheimnisse neu eingegeben werden, versiegelte lassen sich mit Passkey oder Passphrase aus einer Sicherung wiederherstellen.

## 7. Anmeldung an der Broker-Seite und Step-up

> **Teilweise abgelöst:** Der GitHub-Login wandert vom Broker in die Frontdoor und gilt für alle Webseiten ([Spec 015](../015-frontdoor-github-login/spec.md)). Dort ist auch geklärt: eine **OAuth App** mit `read:user` (das 2FA-Feld ist nur dafür dokumentiert), und weil Funnel und Serve künftig beide auf Port 443 laufen, reicht **eine** Rückruf-URL. Die Annahme unten, eine OAuth App habe nur eine Rückruf-URL, ist überholt (inzwischen bis zu 10). Der Passkey-Step-up bleibt Sache des Brokers.

Drei Schichten, jede mit eigenem Zweck:

1. **Frontdoor-Login** (vorhanden, Spec 008/011): hält das Internet von `/broker/` fern. Gegen Rollen wirkungslos (Sitzung fälschbar, Abschnitt 1).
2. **Broker-Login per GitHub-OAuth** (Wunsch des Nutzers): eigene Broker-Sitzung, unabhängig von pocket-server.
3. **Step-up per Passkey** (WebAuthn, Nutzerprüfung verlangt): vor Eingabe, Ersetzen, Freigabe, Verlängerung, Wechsel der Schutzklasse und Aufheben von „Alles sperren“; gilt danach 15 Minuten. Entziehen, Ablehnen und „Alles sperren“ gehen ohne Step-up (sicherer machen braucht keine Hürde).

### GitHub-OAuth mit genau einem erlaubten Konto

- **Ablauf:** OAuth-App bei GitHub, Authorization-Code-Flow mit `state` und PKCE, Rückruf auf `/broker/auth/callback`. Der Broker tauscht den Code gegen ein Token, ruft `GET /user` ab, vergleicht die **numerische Konto-ID** (nicht nur den Login-Namen, der sich umbenennen lässt) mit dem einen erlaubten Konto und **verwirft das Token sofort**. Das erlaubte Konto steht nur auf dem Server (`/etc/pocket-concierge/broker.env`, im Repo nur als Platzhalter), das Client-Geheimnis der OAuth-App als systemd-Credential.
- **Scope und 2FA:** Laut GitHub-Doku liefern OAuth- und klassische Tokens die *private* Antwort von `GET /user`, zu der `two_factor_authentication` gehört, schon mit **`read:user`**; die breite Scope `user` (Lesen **und Schreiben** des Profils, dazu `user:email`, `user:follow`) ist dafür **nicht** nötig. Ohne Scope gibt es nur die öffentliche Antwort ohne dieses Feld; für die reine Identität (ID, Login) reicht das schon. Abwägung: `read:user` ist nur lesend und das Token wird sofort verworfen, die Breite ist also vertretbar; `user` wäre unnötig breit.
- **2FA erzwingen?** Empfehlung: ja, prüfen (`two_factor_authentication == true`, sonst Ablehnung mit Hinweis), weil es nichts kostet. Aber ehrlich: Das Feld sagt nur, dass 2FA **eingerichtet** ist, nicht, dass sie bei **dieser** Anmeldung benutzt wurde; ist der Browser schon bei GitHub angemeldet, fragt GitHub gar nicht neu. GitHub verlangt 2FA ohnehin von allen, die Code beitragen (seit 2023). Der eigentliche zweite Faktor für heikle Aktionen ist deshalb der Passkey-Step-up.
- **Zonen:** Eine OAuth-App hat eine Rückruf-URL, und GitHub verlangt, dass Host und Port der `redirect_uri` dazu passen. Tailnet (443) und Funnel (8443) unterscheiden sich im Port. Folge: zwei OAuth-Apps (je Zone eine) oder Broker-Login nur in einer Zone. Vorschlag: eine App je Zone, beide Client-Geheimnisse als Credentials.
- **Abhängigkeit vom Netz:** Ist GitHub nicht erreichbar, ist auch kein Broker-Login möglich. Nutzung durch Rollen läuft weiter; Entziehen und „Alles sperren“ gibt es zusätzlich am Terminal (`sudo pocket-broker lock`).

### Passkey (WebAuthn) als Step-up

- **Relying Party:** Hostname der Frontdoor; gilt für beide Zonen (WebAuthn bindet an den Host, nicht an den Port). Erster Passkey wird per Einmal-Link registriert, den `sudo pocket-broker passkey-add` am Terminal ausgibt (gültig 10 Minuten), damit ein abgegriffenes Passwort oder GitHub-Konto keinen eigenen Passkey anlegen kann. Weitere Passkeys nur mit Step-up.
- **Bibliothek:** `webauthn` (py_webauthn, Duo Labs, BSD-3-Clause, Version 3.0.1 vom 2026-09-25, Python ab 3.10). Abhängigkeiten laut PyPI: `cryptography>=49`, `cbor2`, `pyOpenSSL`, `pyasn1`, `pyasn1-modules`. Das sind fünf Pakete, davon ist `cryptography` für die Verschlüsselung ohnehin nötig. Die übrigen sind klein und verbreitet. Selbst bauen (nur ES256 und Ed25519, Attestierung „none“, eigener CBOR-Parser) wären rund 200 Zeilen sicherheitskritischer Code; nicht empfohlen.
- **PRF für das Entsperren** (Abschnitt 6): beim Step-up mit derselben Zeremonie abrufbar; der Browser gibt den Wert an die Seite, die ihn an den Broker schickt. Der Wert verlässt den Host nicht.
- **TOTP** (RFC 6238, ohne Zusatzpaket) bleibt als Rückfall denkbar, wenn ein Gerät keinen Passkey kann; im MVP nicht nötig.

### Verworfene Alternative

- **Eingabe und Freigabe nur aus dem Tailnet, ohne eigenen Faktor:** einfach, aber die Zone erkennt der Broker nur an einer Kopfzeile der Frontdoor, die lokale Prozesse selbst setzen können. Schützt nach H1 nicht gegen eine Rolle. Kann zusätzlich gelten (Step-up und Tailnet), ersetzt den Step-up aber nicht.

## 8. Später: GitHub-PAT, MCP-Server Dritter, Bestätigung je Aufruf

- **GitHub:** API-Aufrufe (`gh api`) über „benutzen“ mit Ziel-Bindung an `api.github.com`; `git push` über einen Credential-Helfer (`pocket-secret git-credential`) als „übergeben“. Damit ist das PAT nicht mehr dauerhaft in `~/.config/gh/`, aber für einen Push kurz in der Rolle sichtbar. Ganz ohne Token in der Rolle erst, wenn der Broker den Git-Transport vermittelt (Spec-Version 2026-11-28, User Story 6).
- **MCP-Server Dritter:** Der Broker startet sie als Kindprozesse unter seiner Kennung mit den Zugangsdaten in deren Umgebung und reicht ihre Tools über einen eigenen MCP-Endpunkt an die Rollen weiter, gefiltert nach Freigaben. Das ist der „eine MCP-Server je Rolle“ der ursprünglichen Spec. Selbst bauen oder ein bestehendes MCP-Gateway nutzen, entscheidet der Plan dieser Ausbaustufe.
- **Bestätigung je Aufruf** für schreibende Tools (Mail senden, PR mergen) über Karten an die Geräte (Spec 004, 006) bleibt wie in der Fassung vom 2026-11-28 vorgesehen, als spätere Ausbaustufe.


## 9. Entscheidungen des Nutzers (2026-11-30)

| Nr. | Frage | Entscheidung |
| --- | --- | --- |
| Speicher (ersetzt E3) | Wo liegen die Geheimnisse, was passiert nach dem Reboot? | **OpenBao**, selbst gehostet unter eigenem Systemnutzer, nur lokal erreichbar. Nach jedem Neustart **versiegelt**. Entsperren über die Broker-Seite nach Login und Passkey-Step-up; der Broker reicht die Eingabe an `sys/unseal` durch und speichert oder protokolliert sie nicht. Auto-Unseal nur später und nur auf Wunsch (offener Punkt). |
| E1 | Architektur und Härtung | **Option 2:** eigener Dienst `pocket-broker` unter eigenem Systemnutzer vor OpenBao. Rollen sprechen nur per Unix-Socket mit dem Broker, nie mit OpenBao. Der Broker führt HTTP-Zugriffe stellvertretend aus. **Härtung H1** folgt direkt danach als eigenes Vorhaben ([Spec 016](../016-haertung-h1/spec.md), Skizze). |
| E2 | Anmeldung | Die **Frontdoor** meldet künftig über GitHub an (ein erlaubtes Konto, numerische ID, 2FA-Prüfung), für Tailnet und öffentlichen Eingang ([Spec 015](../015-frontdoor-github-login/spec.md)). Kein eigener GitHub-Login im Broker. Der **Passkey-Step-up** bleibt im Broker. |
| E4 | Nutzungsart „lesen“ | Nicht entschieden, Empfehlung gilt: im MVP nur „benutzen“. |
| Nachtrag | Privilegierte Aktionen nach H1 | Ohne allgemeines sudo laufen privilegierte Aktionen als Anfrage über den Broker, freigegeben per Passkey, ausgeführt von einem eng begrenzten root-Helfer; eine kleine Allowlist bleibt per sudoers ohne Rückfrage (Abschnitt 14, Spec 016). |

## 10. OpenBao: Installation, Speicher, Erreichbarkeit, Härtung

OpenBao ist der Community-Fork von HashiCorp Vault unter der Linux Foundation (OpenSSF), Lizenz **MPL-2.0** (GitHub-Metadaten des Repos `openbao/openbao`). Aktuelle Version bei Recherche: **v2.7.3** vom 2026-11-19.

### Installation

- **Paket von GitHub-Releases:** Für Linux gibt es je Release `openbao_<version>_linux_<arch>.deb` (auch `.rpm`, `.pkg.tar.zst`, `.tar.gz`), jeweils mit `.gpgsig`, `.sigstore.json` (cosign) und SBOM. Ein apt-Repository für Debian/Ubuntu bietet das Projekt laut Installationsseite nicht an (Pakete in den Distributionen gibt es für Arch und Fedora/EPEL).
- **Prüfung:** `checksums.txt` per GPG (`gpg --verify checksums.txt.gpgsig checksums.txt` mit dem auf openbao.org veröffentlichten Schlüssel) oder per `cosign verify-blob` mit dem Sigstore-Bündel; danach `sha256sum --ignore-missing --check`.
- **Vorschlag für den Plan:** `setup-host.sh` installiert eine **im Repo festgelegte Version** mit **im Repo festgelegter SHA-256** des `.deb` (`POCKET_OPENBAO_VERSION`, `POCKET_OPENBAO_SHA256`). Wer die Version anhebt, prüft Signatur und Prüfsumme einmal beim Pull Request (GPG oder cosign) und trägt die neue Prüfsumme ein. So braucht der Host weder `cosign` noch einen Schlüsselbund und installiert nie etwas Ungeprüftes; ein Update von OpenBao ist eine bewusste Änderung im Repo.
- **Was das Paket mitbringt** (Quelltext `.release/linux/` zum Tag v2.7.3): Systemnutzer `openbao`, Unit `openbao.service` (`Type=notify`, `User=openbao`, `ProtectSystem=full`, `ProtectHome=read-only`, `PrivateTmp`, `PrivateDevices`, `NoNewPrivileges`, `CapabilityBoundingSet=CAP_SYSLOG`, `MemorySwapMax=0`), Beispielkonfiguration `/etc/openbao/openbao.hcl` mit **TCP-Listener auf `0.0.0.0:8200`** und selbst signiertem Zertifikat aus dem `postinst`. Das Paket startet den Dienst nicht selbst. Die Beispielkonfiguration wird vor dem ersten Start durch unsere ersetzt.

### Speicher-Backend

- **`file` ist entfernt** (veraltet seit Mitte 2026, entfernt in v2.7.0; das Linux-Paket nutzt seitdem `pebbledb`, CHANGELOG GH-2849 und GH-4088).
- **`pebbledb`** (neu seit September 2026, GH-3879): eingebettet, dauerhaft, Transaktionen, **ohne Hochverfügbarkeit**, „für dauerhafte Einzelserver“. Braucht **keinen** Cluster-Port.
- **`raft`** (Integrated Storage): erprobter, mit Snapshots (`bao operator raft snapshot save`), verlangt aber `cluster_addr`, also einen zusätzlichen TCP-Port (z. B. `127.0.0.1:8201`), auch bei einem Knoten.
- **Empfehlung: `pebbledb`.** Ein Knoten genügt, kein TCP-Port, Standard des Pakets. Sicherung: Daten sind im Ruhezustand ohnehin verschlüsselt; gesichert wird das Datenverzeichnis bei gestopptem Dienst bzw. per Dateisystem-Snapshot. Wer Online-Snapshots will, nimmt `raft` mit Cluster-Port nur an `127.0.0.1` (Rückfall, im Plan zu entscheiden).

### Erreichbarkeit nur lokal

- **Unix-Socket-Listener** (`listener "unix"` mit `address`, `socket_mode`, `socket_user`, `socket_group`; Doku „unix listener“). Vorschlag: `/run/openbao/openbao.sock`, Eigentümer `openbao`, Gruppe `pocket-broker`, Modus `0660`. Damit erreichen nur der Broker und root OpenBao. TLS auf dem Socket ist nicht nötig, weil die Verbindung den Kernel nie verlässt; der Zugriff hängt an Dateirechten.
- **Kein TCP-Listener**, `ui = false` (die eingebaute UI läuft sonst auf jedem Listener unter `/ui`). Damit ist OpenBao weder aus dem Tailnet noch über die Frontdoor erreichbar, und eine Rolle kommt nicht direkt an die API.
- Rückfall, falls ein Werkzeug TCP verlangt: `127.0.0.1:8200` mit TLS (eigenes Zertifikat nur für `127.0.0.1`). Nicht empfohlen, weil Rollen jeden lokalen Port erreichen.

### Härtung

- **mlock gibt es nicht mehr:** OpenBao hat mlock mit 2.0.0 entfernt, `disable_mlock` ist wirkungslos (CHANGELOG GH-363). Ersatz: kein Auslagern in Swap. Das Paket setzt `MemorySwapMax=0`; der Host hat standardmäßig keine Swap-Datei (prüfen und in `pocket-status` melden). Dazu `LimitCORE=0` gegen Speicherabbilder.
- **systemd-Drop-in** über die Paket-Unit hinaus (im Plan zu prüfen, ob OpenBao damit startet): `ProtectSystem=strict` mit `ReadWritePaths=` nur für das Datenverzeichnis, `ProtectHome=yes`, `RuntimeDirectory=openbao`, `PrivateNetwork=yes` (Unix-Sockets mit Pfad funktionieren über Netz-Namensräume hinweg; OpenBao braucht ohne TCP-Listener kein Netz), `RestrictAddressFamilies=AF_UNIX`, `ProtectKernelTunables`, `ProtectKernelModules`, `ProtectControlGroups`, `RestrictNamespaces`, `LockPersonality`, `SystemCallArchitectures=native`, `UMask=0077`.
- **Audit-Gerät** `file` von OpenBao zusätzlich zum Protokoll des Brokers: Es hasht Werte per HMAC, Klartext erscheint dort nicht. Pfad unter `/var/log/openbao/`, nur `openbao` lesbar.
- **Keine Plugins**, keine weiteren Auth-Methoden als AppRole (Abschnitt 11).

## 11. Unseal, Wiederherstellung, Root-Token und Zugang des Brokers

### Was OpenBao vorgibt

- Standard ist das **Shamir-Siegel**: Ein Unseal-Schlüssel schützt den Root-Schlüssel, der den Schlüsselbund verschlüsselt; er wird in Anteile zerlegt, eine Schwelle von Anteilen setzt ihn wieder zusammen. **Nach jedem Start ist OpenBao versiegelt** (Doku „Seal/Unseal“).
- `bao operator init` hat als Standard **5 Anteile, Schwelle 3** (`-key-shares`, `-key-threshold`). Erlaubt ist **1 von 1**; **mehrere Anteile mit Schwelle 1 lehnt OpenBao ab** (Prüfung in `internal/vault/seal.go`), denn dann wäre jeder Anteil der ganze Schlüssel.
- `POST /sys/unseal` nimmt **einen** Anteil je Aufruf (`key`), `reset` verwirft eingegebene Anteile; Antwort mit `sealed`, `t`, `n`, `progress`. Der Endpunkt braucht kein Token. `GET /sys/seal-status` ist ebenfalls ohne Anmeldung abfragbar.
- **Recovery-Schlüssel gibt es nur bei Auto-Unseal** (HSM, KMS, Transit). Beim Shamir-Siegel sind die Unseal-Anteile zugleich der Weg zu einem neuen Root-Token (`bao operator generate-root` bzw. `/sys/generate-root-token`) und zum Wechsel des Schlüssels (`bao operator rotate-keys`).

### Bewertung 1 von 1 gegen 2 von 3

| | 1 von 1 | 2 von 3 |
| --- | --- | --- |
| Eingabe nach Neustart | ein Wert | zwei Werte |
| Ein Nutzer, alle Anteile bei ihm | – | kein Gewinn an Trennung; nur Schutz, wenn die Anteile an **verschiedenen** Orten liegen |
| Verlust eines Orts (Passwortmanager weg) | Ersatzkopie nötig, sonst alles verloren | ein Anteil darf fehlen |
| Diebstahl eines Orts | reicht zum Entsperren (zusammen mit Zugriff auf die Broker-Seite und Passkey bzw. root) | reicht nicht |
| Häufigkeit | nach jedem Reboot (Wartung, ADR 24: nur bei Bedarf, nicht jede Nacht) | dito, doppelte Arbeit |

**Empfehlung: Shamir 1 von 1**, plus **eine Offline-Kopie** des Unseal-Schlüssels als Wiederherstellung. Begründung: Ein einzelner Nutzer hält ohnehin alle Anteile; 2 von 3 verdoppelt die Eingabe nach jedem Reboot und schützt nur, wenn die Anteile wirklich getrennt lagern. Der Unseal-Schlüssel allein öffnet nichts von außen: Wer ihn hat, braucht noch die Broker-Seite (GitHub-Login und Passkey) oder root auf dem Host. Ablage: im Passwortmanager des Nutzers (zum Einfügen auf der Broker-Seite) und als Ausdruck bzw. auf einem Datenträger an einem sicheren Ort. Wer stärkeren Schutz will, wählt 2 von 3 mit getrennten Orten (Passwortmanager, Papier, zweites Gerät) und nimmt die doppelte Eingabe in Kauf. Wechsel später jederzeit per `bao operator rotate-keys`, ohne Daten neu einzugeben.

**Wiederherstellungsschlüssel:** Beim Shamir-Siegel ist die Offline-Kopie des Unseal-Schlüssels die Wiederherstellung (Root-Token neu erzeugen, Schlüssel wechseln, Server aus Sicherung wiederherstellen). Ist jede Kopie verloren, sind die Geheimnisse verloren; Freigaben und Protokoll im Broker bleiben, die Tokens müssen bei den Diensten neu erzeugt werden. Das ist gewollt (kein Hintertürschlüssel auf dem Server).

### Einrichtung und Root-Token

1. `sudo pocket-broker init` (am Terminal, root): startet OpenBao, ruft `operator init -key-shares=1 -key-threshold=1` auf und zeigt den Unseal-Schlüssel **einmal** am Terminal an (nie in Datei, Journal oder Inbox), mit der Bitte, ihn im Passwortmanager und offline abzulegen; Bestätigung durch erneute Eingabe.
2. Mit dem Root-Token, nur im Speicher des Einrichtungsprozesses: KV-Version 2 unter `pocket/` einhängen, Audit-Gerät `file` anlegen, Auth-Methode AppRole aktivieren, Policy `pocket-broker` (nur `pocket/data/*`, `pocket/metadata/*` lesen, schreiben, löschen; `sys/seal-status` ohnehin offen; kein `sys/*`, kein `auth/*`), AppRole `pocket-broker` mit dieser Policy (Token-TTL 1 h, verlängerbar bis 24 h, `secret_id_num_uses=0`, `secret_id_ttl=0`, `token_type=service`).
3. **Root-Token sofort widerrufen** (`bao token revoke -self`). Braucht man später wieder root in OpenBao (neue Policy, Version-Upgrade mit Migration), erzeugt `bao operator generate-root` mit dem Unseal-Schlüssel ein neues, das danach wieder widerrufen wird.

### Zugang des Brokers zu OpenBao

- **AppRole** (Pull-Modus): `role_id` und `secret_id` liegen als **verschlüsseltes systemd-Credential** (`systemd-creds encrypt`, Datei in `/etc/credstore.encrypted/`, nur root) und kommen per `LoadCredentialEncrypted=` nur in den Prozess von `pocket-broker`.
- **Nach einem Reboot:** OpenBao ist versiegelt, das Credential ist da, aber nutzlos. Nach dem Entsperren meldet sich der Broker per AppRole an, bekommt ein kurzlebiges Token (1 h) und verlängert es; läuft es ab oder wird OpenBao neu versiegelt, meldet er sich erneut an. Das Token liegt nur im Speicher.
- **Warum das reicht:** Der Kern des Schutzes ist der Unseal-Schlüssel, der nie auf dem Server liegt. Wer Platte oder Snapshot hat, hat auch das AppRole-Credential, aber die Daten bleiben ohne Unseal-Schlüssel verschlüsselt. Auf dem laufenden, entsperrten Host bleibt root außerhalb des Schutzes (Stufe F). Nach H1 erreicht eine Rolle weder das Credential noch den OpenBao-Socket.
- **Verworfen:** periodisches Token als Datei (würde verfallen, wenn OpenBao länger versiegelt ist als die Periode), Root-Token im Broker (viel zu breit), TLS-Zertifikat als Auth (`cert`) über einen TCP-Listener (bräuchte TCP).
- **Rotation:** `secret_id` lässt sich mit einem neu erzeugten Root-Token tauschen; im MVP nicht automatisiert.

### Entsperren über die Webseite

- Seite `/broker/unseal` hinter Frontdoor-Login; Formular erst nach **Passkey-Step-up** (WebAuthn mit Nutzerprüfung).
- Das Feld ist ein Passwortfeld ohne Autovervollständigung durch den Browser-Verlauf; die Seite schickt den Wert per `POST` mit CSRF-Token. Der Broker reicht ihn **unverändert und sofort** an `POST /sys/unseal` über den OpenBao-Socket weiter und vergisst ihn (keine Variable länger als die Anfrage, kein Protokoll, kein Journal, keine Fehlermeldung mit Inhalt). Protokolliert wird nur „Entsperrversuch: ok/falsch, Fortschritt t/n“.
- Bremse: nach 5 Fehlversuchen in 15 Minuten 15 Minuten Pause; jeder Fehlversuch im Protokoll und als Hinweis an den Concierge.
- Die Frontdoor protokolliert keine Bodies (Spec 011, `log_format` ohne Body), nginx puffert den Body nur im Speicher bzw. in einem privaten Temp-Ordner (`client_body_temp_path`, Body unter 1 KB bleibt im Speicher). Im Plan prüfen: `client_body_buffer_size` groß genug, damit nichts auf Platte geht.
- Später, nur auf Wunsch: Unseal-Schlüssel im Browser mit einem Passkey-PRF-Wert verschlüsselt ablegen, damit das Entsperren ein Fingerabdruck ist. Auto-Unseal (Transit eines zweiten Rechners, KMS) ebenfalls nur auf Wunsch; beides offener Punkt.

## 12. Verhalten bei versiegeltem OpenBao

- **Broker läuft weiter**, auch wenn OpenBao versiegelt ist. Die Webseite zeigt oben „Tresor versiegelt – entsperren“. Anfragen stellen, Freigaben ansehen, entziehen, ablehnen, „Alles sperren“ und das Protokoll gehen weiter, weil diese Daten im Broker (SQLite) liegen; nur Geheimnisse anlegen, ersetzen und benutzen geht nicht.
- **Rolle ruft `pocket-secret http …` auf:** Der Broker antwortet sofort mit dem Fehler `sealed` (Text: „Tresor versiegelt, wartet auf Entsperren durch den Nutzer“); `pocket-secret` endet mit **Exit-Code 75** (`EX_TEMPFAIL`), damit Skripte „später wieder“ von „verboten“ (77, `EX_NOPERM`) unterscheiden. Mit `--wait <Dauer>` (höchstens 30 Minuten) wartet der Aufruf, bis entsperrt ist, und läuft dann normal weiter. Standard: nicht warten. Schreibende Requests werden nie gepuffert und später von selbst ausgeführt.
- **Hinweis an den Concierge:** einmal je Versiegelungs-Episode (nach dem Start bzw. nach dem Neu-Versiegeln) und zusätzlich beim ersten abgelehnten Aufruf, wenn der erste Hinweis älter als 6 Stunden ist. Inhalt ohne Geheimnis: „Broker versiegelt seit <Zeit>; wartende Nutzungen: n“. Der Concierge schickt dem Nutzer eine Karte „Broker entsperren“ mit Verweis auf `/broker/unseal`. Weg: Der Broker schreibt nicht in Rollen-Verzeichnisse (andere Kennung); er legt seinen Zustand ohne Geheimnisse in `/run/pocket-broker/state.json` ab, und ein kleiner Dienst unter der Rollen-Kennung (Vorschlag: Teil von `pocket-watch` oder eigener Timer) liefert den Hinweis per `pocket-inbox`. Im Plan festzulegen.
- **Nach dem Entsperren:** Broker meldet sich per AppRole an, Status „entsperrt“, Concierge bekommt „Broker entsperrt“ (damit er wartende Aufgaben anstoßen kann), wartende `--wait`-Aufrufe laufen weiter.
- **`pocket-status`** zeigt: OpenBao läuft, versiegelt ja/nein (seit wann), Broker angemeldet ja/nein.
- **Bewusst nicht:** automatisches Versiegeln nach Leerlauf (später möglich), Zwischenspeichern von Geheimnissen im Broker über das Versiegeln hinaus. Versiegelt der Nutzer über „Alles sperren + versiegeln“ (`PUT /sys/seal`, braucht ein Token mit `sys/seal`-Recht; im MVP nur am Terminal mit `sudo pocket-broker seal`), verwirft der Broker sein Token.

## 13. Zusammenspiel mit dem Bilderrahmen-Upload (Spec 014)

- Der Server zeichnet das Bild (`GET /internal/render/picpak`, Spec 014). Ein kleiner Upload-Dienst unter der Dienst- bzw. Rollen-Kennung holt es und ruft `pocket-secret http <rahmen> PUT '/api/push/v1/frames/{frame_id}/image' --body @bild.png --type image/png` auf. Identität für Freigaben: `dienst:<unit>`.
- **Wann:** nach jeder neuen Tageskarte und zu festen Zeiten, aber nur, wenn sich die Prüfsumme des Bildes geändert hat (offener Punkt aus arc42 13 wird damit beantwortet; Zeiten im Plan).
- **Versiegelt:** Der Upload endet mit 75; der Dienst merkt sich „ausstehend“ (nur das neueste Bild, kein Stau alter Bilder) und versucht es nach der Meldung „entsperrt“ bzw. beim nächsten Lauf erneut. Der Rahmen zeigt bis dahin das alte Bild; ein Hinweis „Stand <Zeit>“ auf dem Bild bleibt offener Punkt (arc42 13).
- **Fehler des Dienstes** (4xx/5xx) gibt der Broker als Status zurück; 401/403 bedeutet „Token prüfen“ und erzeugt einen Hinweis an den Concierge.
- Das Token je Rahmen liegt als Geheimnis vom Typ „HTTP-Zugang“ in OpenBao (`pocket/data/<name>`): Wert, dazu im Broker die Ziel-Bindung (Basis-URL, Methode `PUT`, Pfadmuster) und Attribute (Rahmen-ID). Ziel-Bindung und Attribute liegen im Broker, nicht in OpenBao, damit sie auch bei versiegeltem Tresor angezeigt werden; der Wert liegt nur in OpenBao.

## 14. Privilegierte Aktionen nach Härtung H1 (Nachtrag des Nutzers)

Nach H1 hat der Agenten-Nutzer kein allgemeines sudo mehr ([Spec 016](../016-haertung-h1/spec.md)). Privilegierte Arbeit läuft dann auf drei Wegen:

1. **Allowlist per sudoers, ohne Rückfrage:** wenige bekannte, ungefährliche Befehle mit festem Argumentmuster.
2. **Anfrage „privilegierte Aktion“ an den Broker:** vordefinierte Aktion mit Parametern (oder ausnahmsweise ein freier Befehl), Zweck, anfragende Rolle (cgroup). Der Nutzer sieht die Aktion wörtlich auf `/broker/` und gibt sie per Passkey frei, einmalig oder für eine Zeitspanne. Ein eng begrenzter root-Helfer führt sie aus; Ausgabe zurück an die Rolle, alles im Protokoll.
3. **Immer nur einmalig freigebbar:** Paketinstallation, Netzwerk, Firewall, freie Befehle.

### Allowlist: kritisch geprüft

| Befehl | Bewertung |
| --- | --- |
| `pocket-site` | Unbedenklich, wenn das Werkzeug selbst Ziele prüft (Ordner nur unterhalb von `~/roles/<rolle>/`, Ports nur `127.0.0.1`, Namen nach Muster) und nginx die Konfiguration mit `nginx -t` prüft (Spec 011). Schreibt nur die Frontdoor-Konfiguration. |
| `systemctl restart` für eigene Dienste | Nur über einen kleinen Wrapper (`pocket-restart <unit>`), **nicht** als sudoers-Zeile mit `*`: In sudoers passt `*` auch auf Leerzeichen, `systemctl restart pocket-role@*` erlaubte also `systemctl restart pocket-role@x ssh.service` bzw. weitere Argumente. Der Wrapper prüft den Namen gegen `pocket-role@[a-z0-9-]+.service`, `pocket-server.service`, `pocket-frontdoor.service`. Ein Neustart ist höchstens eine Störung, kein Weg zu root, solange die Units und die Programme, die sie starten, root gehören. |
| `pocket-web-password --status` | Unbedenklich (nur Lesen, ohne Hash). Fester Argumentvektor in sudoers. |
| `pocket-status` | Unbedenklich, wenn die Ausgabe keine Geheimnisse enthält (FR-033). |
| **`pocket-update`** | **Bleibt ein Weg zu root**, so wie es heute ist: Es holt `origin/main` und führt `host/setup-host.sh` als root aus; die Bau-Rolle darf `main` pushen. Eine kompromittierte Rolle pusht also ein verändertes Setup-Skript und ruft `sudo pocket-update` auf. |

**Absicherung für `pocket-update` (Empfehlung):** Freigabe nach Inhalt, an einen Commit gebunden.

- `pocket-update` (root) holt `origin/main` in **sein eigenes**, root-eigenes Repo (nicht den Arbeitsklon der Rolle) und vergleicht mit dem zuletzt eingespielten Commit.
- Berührt der Unterschied nur Pfade, die nichts als root ausführen oder installieren (Positivliste, z. B. `docs/`, `specs/`, `server/web/`), spielt es ohne Rückfrage ein. Berührt er **irgendetwas anderes** (vor allem `host/`, Abhängigkeitslisten, Vorlagen, die root kopiert), wird daraus eine **Anfrage „privilegierte Aktion“** mit Commit-Hash, Commit-Liste und Diffstat (der vollständige Diff ist auf der Broker-Seite einsehbar). Nach der Freigabe per Passkey spielt der Helfer **genau diesen Commit** ein (`git checkout <hash>`), nicht das, was `main` dann gerade ist.
- Verworfen bzw. nur ergänzend: **Schutz von `main` mit Pflicht-Review** scheitert, weil die Rolle mit dem Token des Nutzers handelt und GitHub eigene Pull Requests nicht vom selben Konto freigeben lässt. **Signaturprüfung von Commits** hilft nur, wenn der Signierschlüssel nicht auf dem Server liegt; Commits über die GitHub-Weboberfläche und die API signiert GitHub selbst („web-flow“), auch die der Rolle. Taugt erst mit einem Schlüssel nur beim Nutzer (z. B. signierter Tag vom eigenen Rechner); höhere Hürde, deshalb nur als Option.

### Ausführung durch den root-Helfer: damit eine Freigabe nicht mehr kann als angezeigt

Einschätzung: Mit **vordefinierten Aktionen** lässt sich das gut beherrschen; ein **freier Befehl** als root ist dagegen grundsätzlich alles, was root kann (ein `apt install` führt Paket-Skripte aus, `bash -c …` jeden Code). Für freie Befehle bleibt deshalb nur „einmalig, deutlich markiert, wörtlich angezeigt“.

| Regel | Umsetzung |
| --- | --- |
| Keine Shell | Ausführung per `execve` mit fester Argumentliste; nie `sh -c`, keine Umleitungen, keine Platzhalter-Expansion. |
| Vordefinierte Aktionen | Katalog im root-eigenen Helfer (nicht im Broker, nicht im Repo-Klon der Rolle), jede Aktion mit festem Programm (absoluter Pfad) und **typisierten Parametern** (Aufzählung, Unit-Name nach Muster, Paketname nach Debian-Regel, Port als Zahl, Pfad nur aus erlaubtem Präfix). Der Helfer validiert selbst, auch wenn der Broker schon geprüft hat. |
| Saubere Umgebung | Umgebung leer, nur `PATH=/usr/sbin:/usr/bin:/sbin:/bin`, `LANG=C.UTF-8`, `HOME=/root`; kein `LD_PRELOAD`, kein `PYTHONPATH`; `cwd=/`; `umask 022`; stdin `/dev/null`. |
| Nichts Schreibbares | Programm, Skript, Unit und Konfiguration einer Aktion dürfen nicht für die Rollen-Kennung schreibbar sein (Prüfung von Eigentümer und Rechten der Datei und ihres Pfads beim Laden des Katalogs). |
| Eingaben aus Rollen-Dateien | Nur als **Kopie** in ein root-eigenes Verzeichnis; die SHA-256 der Kopie steht in der Anzeige und in der Freigabe, ausgeführt wird die Kopie. |
| Hash-Bindung | Der Broker zeigt die kanonische Form (Aktion, argv, Umgebung, Eingabe-Hashes) und bildet daraus eine SHA-256; die Freigabe gilt für genau diesen Hash. Der Helfer baut argv selbst aus Aktion und Parametern, bildet denselben Hash und führt nur bei Gleichheit aus. |
| Grenzen | Zeitlimit je Aktion (Standard 5 Minuten), Ausgabe höchstens 64 KB, bereinigt um bekannte Geheimniswerte und -muster, bevor sie an die Rolle geht. Ausführung als kurzlebige systemd-Unit (`systemd-run --wait --pipe` mit `RuntimeMaxSec`, `ProtectHome=read-only`, `PrivateTmp`), damit Zeitlimit und Kindprozesse sicher enden. |
| Freigabe für eine Zeitspanne | Nur für **exakt dieselbe** Aktion mit denselben Parametern (gleicher Hash), nie „Aktion X mit beliebigen Parametern“. Nicht für Klasse 3. |
| Freie Befehle („raw“) | Nur einmalig, rot markiert („voller root-Zugriff“), argv wörtlich angezeigt, trotzdem ohne Shell ausgeführt. |
| Erreichbarkeit | Helfer über Socket-Aktivierung (`pocket-privd.socket`), Socket nur für `pocket-broker` (Modus 0600 bzw. `SO_PEERCRED`-Prüfung auf dessen UID). Rollen sprechen nie direkt mit dem Helfer. |
| Protokoll | Anfrage, Anzeige-Hash, Freigabe (wer, Passkey, Dauer), Ausführung (Exit-Code, Dauer, Größe der Ausgabe) im Broker-Protokoll; Zeile ohne Ausgabe im Journal. |

Grenze: Auch eine vordefinierte Aktion kann über ihr Ziel mehr bewirken als ihr Name sagt (z. B. ein Dienst-Neustart, dessen Unit ein Programm aus einem schreibbaren Pfad startet). Darum prüft der Katalog nicht nur das Programm, sondern bei Aktionen auf Units auch, dass die Unit-Dateien und deren `ExecStart`-Programme root gehören.

## 15. Empfehlung und MVP (nach den Entscheidungen)

**Architektur:** `pocket-broker` (eigener Systemnutzer, FastAPI wie pocket-server) vor **OpenBao** (eigener Systemnutzer `openbao`, nur Unix-Socket, `pebbledb`, Shamir 1 von 1, Root-Token widerrufen, Broker per AppRole). Anmeldung an `/broker/` über die Frontdoor (GitHub, Spec 015), Step-up per Passkey im Broker. Im MVP nur „benutzen“.

### MVP-Umfang

Muss rein:

1. OpenBao installieren (Version und SHA-256 im Repo), Konfiguration (Unix-Socket, `pebbledb`, `ui = false`, Audit `file`), systemd-Drop-in mit Härtung; `sudo pocket-broker init` (Init 1 von 1, KV v2, Policy, AppRole, Root-Token widerrufen).
2. Dienst `pocket-broker` unter eigener Kennung: Rollen-Socket, Web-Socket hinter der Frontdoor unter `/broker/`, AppRole-Credential per `LoadCredentialEncrypted=`, Status in `pocket-status`. Setup idempotent über `setup-host.sh`.
3. Entsperren auf `/broker/unseal` mit Passkey-Step-up, Durchreichen an `sys/unseal`, ohne Speichern oder Protokollieren des Werts; Verhalten bei versiegeltem Tresor (Abschnitt 12) mit Hinweis an den Concierge.
4. Passkey-Registrierung per Einmal-Link vom Terminal, Step-up 15 Minuten.
5. Geheimnistyp „HTTP-Zugang“: Wert in OpenBao, Ziel-Bindung und Attribute im Broker; Anlegen und Ersetzen nur schreibend.
6. Anfragen, Freigaben (Rolle, Geheimnis, „benutzen“, Dauer), Entziehen, „Alles sperren“; `pocket-secret request | list | http | status`, Rollen-Erkennung per cgroup, Hinweis an den Concierge.
7. Proxy mit Ziel-Bindung, Limits, Entfernen des Werts aus Antworten.
8. Verkettetes Protokoll im Broker, Audit-Gerät in OpenBao.
9. Ende-zu-Ende Bilderrahmen (Abschnitt 13) mit Attrappen-Dienst und Attrappe für OpenBao bzw. einem echten OpenBao im Dev-Modus im Integrationstest.

Kommt später: „übergeben“ und GitHub-PAT, MCP-Server Dritter, Bestätigung je Aufruf, Unseal per Passkey-PRF, Auto-Unseal (nur auf Wunsch), automatisierte `secret_id`-Rotation, privilegierte Aktionen (mit Spec 016), Versiegeln über die Webseite.

**Voraussetzung:** Spec 015 (GitHub-Login der Frontdoor) ist für den MVP nicht zwingend; der Broker verlässt sich für Lesen auf die vorhandene Frontdoor-Sitzung und für alles Verändernde auf den eigenen Passkey. Reihenfolge-Vorschlag: 015 und 005 parallel planbar, 016 danach.

## 16. Quellen (Web, abgerufen 2026-11-30)

GitHub (Anmeldung, 2FA):

- GitHub REST-Doku, „Get the authenticated user“: private Antwort mit `two_factor_authentication` für OAuth- und klassische Tokens mit `read:user` oder `user`: <https://docs.github.com/en/rest/users/users?apiVersion=2022-11-28#get-the-authenticated-user>
- GitHub-Doku, Scopes für OAuth-Apps (`user` = Lesen und Schreiben des Profils, `read:user` = Lesen): <https://docs.github.com/en/apps/oauth-apps/building-oauth-apps/scopes-for-oauth-apps>
- GitHub-Blog, Pflicht zur 2FA für Beitragende ab 13. März 2023: <https://github.blog/news-insights/product-news/raising-the-bar-for-software-security-github-2fa-begins-march-13/>
- Weitere GitHub-Quellen zur Wahl GitHub App gegen OAuth App: [Spec 015, research.md](../015-frontdoor-github-login/research.md).

WebAuthn und PRF:

- py_webauthn auf PyPI (Version, Lizenz, Abhängigkeiten aus den Paket-Metadaten): <https://pypi.org/project/webauthn/>
- Corbado, „Passkeys & WebAuthn PRF for End-to-End Encryption“, Unterstützungsmatrix (Herstellerquelle, Stand Tests August 2026): <https://www.corbado.com/blog/passkeys-prf-webauthn>
- Yubico, Leitfaden zur Schlüsselableitung mit PRF: <https://developers.yubico.com/WebAuthn/Concepts/PRF_Extension/Developers_Guide_to_PRF.html>
- Chromium „Intent to Ship: WebAuthn PRF extension“: <https://groups.google.com/a/chromium.org/g/blink-dev/c/iTNOgLwD2bI>
- 1Password-Community zu einem früheren PRF-Fehler der Browser-Erweiterung: <https://www.1password.community/developers-69/browser-extension-webauthn-prf-extension-not-spec-compliant-24672>

OpenBao:

- Installation, Prüfsummen, GPG und cosign: <https://openbao.org/docs/install/>
- Releases (v2.7.3, Pakete mit `.gpgsig`, `.sigstore.json`, SBOM): <https://github.com/openbao/openbao/releases>
- Lizenz MPL-2.0: <https://github.com/openbao/openbao/blob/main/LICENSE>
- Paket-Unit und Beispielkonfiguration: <https://github.com/openbao/openbao/tree/v2.7.3/.release/linux>
- CHANGELOG (mlock entfernt in 2.0.0, GH-363; `file` entfernt in 2.7.0, GH-2849, GH-4088; `pebbledb`, GH-3879): <https://github.com/openbao/openbao/blob/v2.7.3/CHANGELOG.md>
- Seal/Unseal, Shamir, Recovery-Schlüssel nur bei Auto-Unseal: <https://openbao.org/docs/concepts/seal/>
- `bao operator init` (Standard 5/3, `-recovery-shares` nur Auto-Unseal): <https://openbao.org/docs/commands/operator/init/>
- `/sys/unseal`, `/sys/seal-status`, `/sys/generate-root-token`: <https://openbao.org/api-docs/system/unseal/>, <https://openbao.org/api-docs/system/seal-status/>, <https://openbao.org/api-docs/system/generate-root-token/>
- Unix-Listener: <https://openbao.org/docs/configuration/listener/unix/>
- Speicher `pebbledb` und `raft` (`cluster_addr` Pflicht): <https://openbao.org/docs/configuration/storage/pebbledb/>, <https://openbao.org/docs/configuration/storage/raft/>
- Server-Konfiguration (`ui`, `api_addr`, `cluster_addr`): <https://openbao.org/docs/configuration/>
- AppRole (Pull- und Push-Modus der SecretID): <https://openbao.org/docs/auth/approle/>
- Prüfung „Schwelle 1 nur bei einem Anteil“: `internal/vault/seal.go` im Repo `openbao/openbao`

systemd und sudo:

- `systemd.exec(5)` (`LoadCredentialEncrypted=`, `PrivateNetwork=`, `RestrictAddressFamilies=`, `MemorySwapMax=` in `systemd.resource-control(5)`), `systemd-run(1)`, `systemd.socket(5)`
- `sudoers(5)`, Abschnitt zu Platzhaltern: `*` passt auch auf Leerzeichen in Argumenten

Die Angaben zu externen Secret Managern (Abschnitt 6, K4) sind eine grundsätzliche Bewertung des „Secret Zero“-Problems, keine Produktprüfung.

## 17. Entscheidungen im Plan (2026-11-30, mit dem MVP gebaut)

Format: Entscheidung, Begründung, verworfene Alternativen.

**17.1 Einrichtung in der UI statt `sudo pocket-broker init`** (Vorgabe des Nutzers). Der Broker ruft `sys/init` (1 von 1), entsiegelt mit dem frischen Schlüssel, richtet mit dem Root-Token KV v2 `pocket/`, Audit-Gerät `file`, AppRole und Policy ein und widerruft das Token (`auth/token/revoke-self`). Die Antwort enthält den Schlüssel genau einmal (`no-store`); die Seite lässt ihn zur Kontrolle erneut einfügen und vergleicht nur im Browser. Scheitert ein Schritt nach dem Init, kommt der Schlüssel trotzdem zurück und der Concierge bekommt einen Hinweis („Einrichtung unvollständig“); Wiederherstellung mit `sudo pocket-broker reset-vault --yes`. *Verworfen:* Terminal-Einrichtung (gegen die Vorgabe), Schlüssel per Datei (läge auf dem Server).

**17.2 `disable_clustering = true`.** Mit `pebbledb` und ohne Cluster-Adresse scheitert `sys/unseal` in OpenBao 2.7.3 mit „cluster addresses not found“ (HTTP 500); mit `disable_clustering` entsiegelt OpenBao normal. Geprüft mit der echten Binärdatei (CI-Test `broker/tests/test_openbao.py`). `api_addr` ist dann nicht nötig.

**17.3 Binärdatei statt `.deb`.** Das Paket bringt eine Beispielkonfiguration mit TCP-Listener und erzeugt ein Zertifikat; wir brauchen nichts davon. Die `tar.gz`-Datei enthält nur `bao`. Prüfung bei **jeder** Installation: GPG-Signatur von `checksums.txt` (öffentlicher Schlüssel `openbao-gpg-pub-20240618.asc` im Repo, Fingerabdruck `66D1 5FDD 8728 7219 C8E1 5478 D200 CD70 2853 E6D0` fest im Skript), Eintrag in `checksums.txt` gleich der festgelegten SHA-256, Datei gleich der SHA-256. Eine andere Version braucht `POCKET_OPENBAO_VERSION` **und** `POCKET_OPENBAO_SHA256`. *Verworfen:* cosign (zusätzliche Binärdatei auf dem Host).

**17.4 AppRole-Credential per Spool und `ImportCredential=`.** Der Broker legt `role_id`/`secret_id` nach dem Init in seinen Spool; `pocket-broker spool` (root) verschlüsselt es mit `systemd-creds encrypt --name=pocket-broker.openbao-approle` nach `/etc/credstore.encrypted/`. `pocket-broker.service` holt es mit `ImportCredential=` (systemd ≥ 254; fehlt die Datei, startet der Dienst trotzdem, anders als bei `LoadCredentialEncrypted=`). Ohne nutzbares `systemd-creds` Rückfall auf `/etc/credstore/` (root, 0600). Bis zum nächsten Neustart hält der Broker die Werte im Speicher.

**17.5 Spool mit root-Helfer** für Hinweise und Credential-Dateien. Der Broker darf unter eigener Kennung weder in Inboxen der Rollen noch Dateien für andere Dienstnutzer schreiben. `pocket-broker-spool.path` (DirectoryNotEmpty auf `outbox/` und `notify/`) startet `pocket-broker spool`: Hinweise per `runuser … pocket-inbox --to concierge --from broker`, Credential-Dateien nur für Ziele aus `PKB_DELIVER_TARGETS`, Dateinamen nach festem Muster, höchstens 64 KB, danach `shred -u`. Unbekanntes wird verworfen, damit die path-Unit nicht in eine Schleife gerät. *Verworfen:* Broker in der Gruppe der Rollen-Kennung (bekäme Lesezugriff auf deren Home), Status-Datei mit Abfrage durch `pocket-watch` (mehr Teile, Verzögerung).

**17.6 Systemdienst-Freigaben als Datei für die `CredentialSource`** (Spec 015). Ein Dienst-Zugang (Felder `NAME=wert`) wird an `/etc/pocket-concierge/credentials/<dienst>/<name>` geliefert, Verzeichnis 0700 und Datei 0600 des Dienstnutzers (`systemctl show -p User`). Das Format ist genau das von `server/ghauth.py` (`PDC_GITHUB_CLIENT_ID`, `PDC_GITHUB_CLIENT_SECRET`, `PDC_GITHUB_ALLOWED_ID`); `FileCredentialSource(strict=True)` liest die Datei bei Änderung neu. Spec 015 Teil B muss nur noch `PDC_GITHUB_CREDENTIAL_FILE=/etc/pocket-concierge/credentials/pocket-server/github-oauth` setzen. *Verworfen:* eigene AppRole-Policy je Dienst (pocket-server bräuchte Zugang zum OpenBao-Socket und eigenen Tresor-Code; mit H1 erneut bewerten).

**17.7 Einrichtungsmodus für den ersten Passkey** (Vorgabe des Nutzers). Offen nur ohne Passkey, nur über die Tailnet-Zone mit Allowlist-Login, abschaltbar (`PKB_SETUP_MODE=0`). Die Relying Party (Hostname) und der Origin werden beim ersten Passkey festgehalten; danach lehnt der Broker andere Hosts ab. Nutzerprüfung (`userVerification=required`) bei Registrierung und Step-up. *Verworfen:* Einmal-Link vom Terminal (Fassung von heute Vormittag; gegen die Vorgabe), TOTP.

**17.8 Rollen-Schnittstelle mit der Standardbibliothek.** uvicorn reicht den Socket nicht an die Anwendung durch; `SO_PEERCRED` braucht ihn je Verbindung. `socketserver.ThreadingMixIn` + `http.server`, eine Anfrage je Verbindung, kein Zugriffsprotokoll. `pocket-secret` ist ebenfalls nur Standardbibliothek (`http.client` über `AF_UNIX`).

**17.9 Bereinigung.** Entfernt werden der Wert selbst, seine URL- und Base64-Kodierungen und Tokens mit demselben Präfix (`^[A-Za-z][A-Za-z0-9]{1,7}[_-]` des Werts, dazu ein optionales Präfix je Geheimnis) – in Body, Kopfzeilen und Fehlermeldungen. Nach dem Kürzen einer langen Antwort wird ein angeschnittener Wert am Ende entfernt. `Set-Cookie` geht nie an die Rolle.

**17.10 OpenBao in der CI.** Leicht möglich: Die CI lädt die festgelegte Version, prüft sie mit derselben Funktion wie der Host und startet sie im Server-Modus (nicht Dev-Modus) mit der Konfiguration aus `host/lib/broker.sh`, aber mit Socket im Temp-Ordner. Der Test geht Init, AppRole, KV, Neustart (versiegelt), falscher Schlüssel, Entsperren durch und prüft, dass das Datenverzeichnis das Test-Token nicht im Klartext enthält. Alle anderen Tests nutzen die Attrappe, damit sie ohne Netz laufen.

**17.11 Sitzungen und Step-up im Speicher.** Broker-Sitzungen (Cookie `__Host-pkb`, 12 h) und Step-up (15 min) leben nur im Speicher: Ein Neustart des Brokers verlangt einen neuen Step-up. Das ist gewollt einfach; nichts davon ist ein Geheimnis, das auf Platte müsste.
