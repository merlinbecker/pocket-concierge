# Research: Rechte-Broker, Architektur-Optionen (Neufassung 2026-11-30)

Grundlage für die Entscheidung des Nutzers zur Neufassung von [spec.md](spec.md). Noch kein Plan: Diese Datei vergleicht Optionen, bewertet Schlüsselverwaltung und Bedrohungsmodell und empfiehlt einen MVP-Umfang. Technische Einzelheiten (Dateinamen, Pfade, Bibliotheken) sind Vorschläge für den späteren Plan.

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

## 9. Empfehlung

**Option 2** (eigener Dienst unter eigener Kennung), **Anmeldung** per GitHub-OAuth (`read:user`, genau ein Konto, 2FA-Prüfung) hinter dem Frontdoor-Login, **Step-up per Passkey** für alles, was Geheimnisse oder Rechte erweitert, **gestufte Schlüssel** (normal automatisch per systemd-creds, versiegelt per Passkey-PRF oder Passphrase), im MVP nur die Nutzungsart **benutzen**. Begründung: gleiche Bedienung wie Option 1 für rund 40 % Mehraufwand, aber die einzige Option, die mit der Härtung H1 ohne Umbau echten Schutz gegen eine kompromittierte Rolle bietet; Login und Step-up hängen nicht an der fälschbaren Sitzung von pocket-server. Option 3 ist ein guter Baustein für feste Dienste des Servers und kann später neben Option 2 bestehen; als Hauptweg fehlen ihr Freigaben, Widerruf und Audit. Ein externer Secret Manager bringt ohne KMS beim Anbieter keinen grundsätzlichen Gewinn.

Ehrlicher Vorbehalt: Solange die Rollen sudo ohne Passwort haben (H0), schützt auch Option 2 nur gegen Versehen, Prompt-Injection, das Internet und begrenzt gegen Datenträger-Abzug. Das steht ausdrücklich in der Spec; H1 ist eine eigene Entscheidung des Nutzers.

### MVP-Umfang

Muss rein:

1. Dienst `pocket-broker` unter eigener Kennung, Rollen-Socket und Web-Socket, Setup idempotent über `setup-host.sh`, Status in `pocket-status`.
2. Verschlüsselte Ablage (AES-256-GCM), Schutzklasse „normal“ mit Schlüssel per systemd-creds; Datenmodell mit Schutzklasse für die spätere Klasse „versiegelt“.
3. Geheimnistyp „HTTP-Zugang“ (Token, Kopfzeilen-Vorlage, Ziel-Bindung, Attribute, Erkennungsmuster für das Entfernen aus Antworten, z. B. ein festes Präfix des Tokens).
4. Webseite `/broker/` hinter der Frontdoor: Broker-Login per GitHub-OAuth, Passkey-Registrierung per Einmal-Link vom Terminal, Step-up per Passkey; Geheimnis anlegen bzw. ersetzen (nur schreiben, Anzeige nur Name und letzte 4 Zeichen), Anfragen freigeben oder ablehnen (Rolle, Geheimnis, Art, Dauer), Freigaben entziehen, „Alles sperren“, Protokoll mit Filter.
5. `pocket-secret request | list | http`, Rollen-Erkennung per cgroup, Hinweis an den Concierge per Inbox.
6. Proxy mit Ziel-Bindung, Größen- und Zeitlimits, Entfernen des Werts aus Antworten.
7. Audit-Protokoll aller Ereignisse in der Broker-Datenbank, Einträge verkettet (Hash des Vorgängers), plus eine Zeile ohne Geheimnis im Journal.
8. Ende-zu-Ende Bilderrahmen: Bild vorbereiten (Größe und Format mit Pillow, außerhalb des Brokers; der Broker transportiert nur Bytes) und per Push-Upload hochladen; Tests mit einem Attrappen-Dienst, der nur ein Test-Token annimmt, und einer Suche nach dem Test-Token in allem, was die Rolle erreicht.

Kommt später: Schutzklasse „versiegelt“ mit Entsperren per Passkey-PRF und Passphrase (zusammen mit dem GitHub-PAT), „übergeben“ (`pocket-secret run`) und GitHub-PAT, MCP-Server Dritter und MCP-Endpunkt für Rollen, Bestätigung je Aufruf über Geräte-Karten, TOTP als Rückfall, Härtung H1 (falls nicht vorgezogen), H2 und Container, verschlüsselte Sicherung außerhalb des Servers.

## 10. Quellen (Web, abgerufen 2026-11-30)

- GitHub REST-Doku, „Get the authenticated user“: private Antwort mit `two_factor_authentication` für OAuth- und klassische Tokens mit `read:user` oder `user`: <https://docs.github.com/en/rest/users/users?apiVersion=2022-11-28#get-the-authenticated-user>
- GitHub-Doku, Scopes für OAuth-Apps (`user` = Lesen und Schreiben des Profils, `read:user` = Lesen): <https://docs.github.com/en/apps/oauth-apps/building-oauth-apps/scopes-for-oauth-apps>
- GitHub-Blog, Pflicht zur 2FA für Beitragende ab 13. März 2023: <https://github.blog/news-insights/product-news/raising-the-bar-for-software-security-github-2fa-begins-march-13/>
- py_webauthn auf PyPI (Version, Lizenz, Abhängigkeiten aus den Paket-Metadaten): <https://pypi.org/project/webauthn/>
- Corbado, „Passkeys & WebAuthn PRF for End-to-End Encryption“, Unterstützungsmatrix (Herstellerquelle, Stand Tests August 2026): <https://www.corbado.com/blog/passkeys-prf-webauthn>
- Yubico, Leitfaden zur Schlüsselableitung mit PRF: <https://developers.yubico.com/WebAuthn/Concepts/PRF_Extension/Developers_Guide_to_PRF.html>
- Chromium „Intent to Ship: WebAuthn PRF extension“: <https://groups.google.com/a/chromium.org/g/blink-dev/c/iTNOgLwD2bI>
- 1Password-Community zu einem früheren PRF-Fehler der Browser-Erweiterung: <https://www.1password.community/developers-69/browser-extension-webauthn-prf-extension-not-spec-compliant-24672>

Die Angaben zu externen Secret Managern (Abschnitt 6, K4) sind eine grundsätzliche Bewertung des „Secret Zero“-Problems, keine Produktprüfung; vor einer Nutzung sind Funktionen und Standort beim jeweiligen Anbieter zu prüfen.
