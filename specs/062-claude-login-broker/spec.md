# Feature Specification: Volle Claude-Anmeldung über den Rechte-Broker

**Feature Branch**: `062-claude-login-broker`
**Created**: 2026-12-21
**Status**: gebaut (Einspielen mit `pocket-update` und erste volle Anmeldung auf `/broker/` stehen aus). Baut auf [Spec 061](../061-claude-anmeldung-broker/spec.md) auf.
**Input**: Auftrag des Nutzers vom 21.12. („jetzt bauen“, einsatzbereit deutlich vor dem Ende der heutigen Anmeldung am 28.12.). Spec 061 liefert ein Token für ein Jahr, aber ohne Remote Control. Der Nutzer will die volle Anmeldung (wie `/login` bzw. `claude auth login`) ebenfalls über einen Knopf auf `/broker/` erneuern, ohne Terminal, damit die Rollen Remote Control behalten.

## Befund

1. **`claude auth login` im Pseudo-Terminal** (Version 2.1.353, leeres temporäres `HOME`, `CLAUDE_CONFIG_DIR=$HOME/.claude`, `BROWSER=/bin/false`, ohne die Anmeldung abzuschließen): Ausgabe „Opening browser to sign in…“, „If the browser didn't open, visit:“, die Adresse `https://claude.ai/oauth/authorize?…` als OSC-8-Link und farbig im Klartext, dann „Paste code here if prompted > “. Keine Ink-Oberfläche. Vor der Anmeldung legt das Programm `.claude/.claude.json` und `.claude/backups/` an.
2. **Wo die Anmeldung liegt.** In `~/.claude/.credentials.json` der Rollen-Kennung (0600, gemeinsam für alle Rollen): oberste Schlüssel `claudeAiOauth` (`accessToken`, `refreshToken`, `expiresAt` in ms, `refreshTokenExpiresAt` in ms, `scopes`, `subscriptionType`, `subscriptionTypeSource`, `rateLimitTier`, `accountUuid`, `organizationUuid`) und `trustedDeviceToken`. Mit `CLAUDE_CONFIG_DIR` liegt die Datei in diesem Ordner.
3. **Laufzeiten.** Das Zugangs-Token gilt etwa 8 Stunden; Claude Code erneuert es selbst und schreibt die Datei dabei neu. Das Refresh-Token hat ein festes Ende (`refreshTokenExpiresAt`, etwa 30 Tage nach der Anmeldung), das `claude auth status --json` als `loginExpiresAt` meldet. Etwa alle 30 Tage braucht es also eine neue Anmeldung im Browser.
4. **Kontodaten** (`oauthAccount`: E-Mail, Organisation, Anzeige) stehen in `~/.claude.json`, nicht in `.credentials.json`. Die Datei ist groß und wird von laufenden Sitzungen ständig geschrieben.

## User Scenarios & Testing

### User Story 1 – Volle Anmeldung ohne Terminal (P1)

Der Nutzer klickt auf `/broker/` „Claude neu anmelden (volle Anmeldung, mit Remote Control)“, folgt dem Link, meldet sich bei claude.ai an und fügt den Code ein. Der Broker übergibt die neue Anmeldung an root, root ersetzt `~/.claude/.credentials.json` der Rollen-Kennung, die Rollen starten im Leerlauf neu und laufen mit Remote Control. Die Seite zeigt „Claude-Anmeldung (voll): gültig bis <Datum>“.

**Acceptance** (nachgebautes `claude`): Link erscheint; nach dem Code liegt die Spool-Marke `claude-anmeldung-voll` mit genau `claudeAiOauth` und `trustedDeviceToken` im Ausgang; im Broker stehen nur Ende und Abo-Art; temporäres `HOME` gelöscht, Prozess beendet; kein Wert in Datenbank, Statusdatei, Hinweisen, Antworten. Falscher Code, unerwartete Schlüssel oder abgelaufene Anmeldung → Fehlermeldung, nichts abgelegt.

### User Story 2 – root ersetzt die Datei sicher (P1)

**Acceptance** (Host-Tests mit Attrappen): gültige Marke → Datei 0600 der Rollen-Kennung ersetzt, vorige als `.credentials.json.vorher`, fremde Schlüssel der vorigen Datei bleiben, `pocket-maintenance restart-idle --voll <alle Rollen>` als eigene Unit. Kaputtes JSON, zusätzliche Schlüssel, abgelaufen, zu groß, Symlink als Marke, Symlink am Ziel oder als `~/.claude` → verworfen, Datei unverändert, kein Neustart. Ausgaben ohne Werte.

### User Story 3 – Erinnerung und Status (P2)

Der Broker erinnert den Concierge 14 und 3 Tage vor `refreshTokenExpiresAt` und am Tag selbst. `pocket-broker status` zeigt „Claude:  Anmeldung (voll) gültig bis …“, `pocket-status` zusätzlich „Claude-Anmeldung (voll): gültig bis …“ aus der Datei selbst, `/broker/` eine Zeile im Bereich „Claude-Anmeldung“.

### Edge Cases

- Tresor versiegelt → die volle Anmeldung geht trotzdem (sie braucht den Tresor nicht).
- Ein Vorgang der anderen Art läuft → Konflikt, erst abschließen oder abbrechen.
- Die Datei erscheint erst kurz nach der Erfolgsmeldung oder nach dem Ende des Programms → der Broker wartet bis zu 3 Sekunden nach dem Ende.
- Anderes Konto als bisher → root spielt ein und warnt im Journal (`~/.claude.json` bleibt).
- Eine laufende Sitzung erneuert ihr Zugangs-Token mit dem alten Refresh-Token, bevor sie neu startet → siehe Annahme 4.

## Requirements

### Functional Requirements

- **FR-001**: Der Anmeldevorgang aus Spec 061 MUSS eine zweite Art `login` kennen: `claude auth login` statt `claude setup-token`, sonst gleicher Rahmen (Kennung `pocket-broker`, temporäres `HOME` 0700, schlanke Umgebung ohne `ANTHROPIC_*`, Link nur von `claude.ai`, `claude.com`, `anthropic.com`, ein Vorgang gleichzeitig, 10 Minuten, Prozessgruppe beenden).
- **FR-002**: Nach dem Code MUSS der Broker `<temp>/.claude/.credentials.json` lesen (kein Symlink, höchstens 16 KiB), prüfen (FR-004) und nur die erlaubten Schlüssel als Spool-Marke `claude-anmeldung-voll` ablegen. Danach Datei überschreiben, temporäres `HOME` löschen.
- **FR-003**: Der Broker DARF die Anmeldung NICHT speichern (kein Tresor). Er hält nur `refreshTokenExpiresAt`, Abo-Art und Zeitpunkt (`claude_full_*` im Zustand).
- **FR-004**: root (`pocket-broker spool` → `host/lib/claude_credentials.py`) MUSS unabhängig vom Broker prüfen: echte Datei, ≤ 16 KiB, JSON-Objekt, oberste Schlüssel nur `claudeAiOauth`, `trustedDeviceToken`; Felder von `claudeAiOauth` nur aus der bekannten Liste mit passenden Typen, Pflichtfelder `accessToken`, `refreshToken`, `expiresAt`, `refreshTokenExpiresAt`, `scopes` (nicht leer); `refreshTokenExpiresAt` in der Zukunft, höchstens 400 Tage. Geschrieben wird das neu aufgebaute Objekt, nicht die Marke.
- **FR-005**: root MUSS danach die Rechte ablegen (Rollen-Kennung, ohne Zusatzgruppen) und `~/.claude/.credentials.json` atomar ersetzen: temporäre Datei im selben Ordner (`O_EXCL`, `O_NOFOLLOW`, 0600), fsync, rename, fsync des Ordners. Genau eine Sicherung `.credentials.json.vorher` (harter Link auf die vorige Datei, 0600). Andere oberste Schlüssel der vorigen Datei bleiben. Symlink als `~/.claude` oder Ziel → Abbruch ohne Änderung.
- **FR-006**: Nach Erfolg MUSS root `pocket-maintenance restart-idle --voll <alle Rollen>` als Unit `pocket-role-neustart-claude-voll` starten: alle laufenden Rollen neu, sobald sie frei sind (Beschäftigt-Erkennung und Verzicht wie Spec 059).
- **FR-007**: Erinnerungen bei ≤ 14, ≤ 3 Tagen und nach Ablauf, je Stufe einmal (Mechanismus aus Spec 061, eigener Zustand `claude_full_reminded`); eine neue Anmeldung setzt zurück.
- **FR-008**: Status ohne Wert: `status.json` mit `claude_full: {state, expires, days, subscription, updated}`; Zeile in `pocket-broker status`; `pocket-status` liest das Ende zusätzlich aus der Datei selbst (nur `refreshTokenExpiresAt`); Seite zeigt die Zeile und den Knopf. In `pocket-status` heißt der unbekannte Zustand einer Rolle „noch nicht erfasst (seit Update nicht neu gestartet)“ statt „?“.
- **FR-009**: Werte DÜRFEN nie in Protokoll, Journal, Hinweisen, Antworten, Statusdatei, Inboxen oder Repos erscheinen.

## Success Criteria

- **SC-001**: Der Nutzer erneuert die volle Anmeldung ohne Terminal in unter 2 Minuten; danach laufen alle Rollen nach ihrem Neustart mit Remote Control.
- **SC-002**: Kein Testlauf findet Refresh-, Zugangs- oder Geräte-Token außerhalb der Spool-Marke und der Zieldatei.
- **SC-003**: Keine ungültige oder manipulierte Marke verändert die Zieldatei.

## Annahmen

1. **`~/.claude.json` bleibt unberührt.** Die Kontodaten (`oauthAccount`) dort gehören zur bisherigen Anmeldung desselben Kontos; sie dienen der Anzeige. Die Datei ist groß und wird von laufenden Sitzungen ständig neu geschrieben, ein Zusammenführen durch root wäre ein Wettlauf mit ihnen. Meldet sich der Nutzer mit einem anderen Konto an, spielt root trotzdem ein und warnt im Journal (abweichende `accountUuid`); die Anzeige kann dann bis zur nächsten Aktualisierung durch Claude Code das alte Konto nennen.
2. **Die Struktur der Datei bleibt so** (gesehen mit 2.1.353). Ein neues Feld führt zu einer sichtbaren Ablehnung; dann die Liste in `claudelogin.py` und `claude_credentials.py` erweitern. Vor dem ersten Einsatz lässt sich die heutige Datei ohne Ausgabe von Werten prüfen: `python3 -I host/lib/claude_credentials.py check ~/.claude/.credentials.json`.
3. **Sicherung im Home, nicht bei root.** Die Rollen-Kennung kann die Anmeldung ohnehin lesen; eine Kopie bei root wäre ein zusätzlicher Ort für dieselben Werte. Die Sicherung liegt mit denselben Rechten daneben und lässt sich ohne root zurückholen.
4. **Laufende Sitzungen.** Ob eine laufende Sitzung die ersetzte Datei neu liest, ist nicht dokumentiert. Darum starten alle Rollen neu. Bis dahin (bei beschäftigten Rollen höchstens `RETRIES × DELAY`, Standard 1 Stunde) könnte eine Sitzung ihr Zugangs-Token mit dem alten Refresh-Token erneuern und die Datei mit der alten Anmeldung überschreiben. `pocket-status` zeigt das Ende aus der Datei selbst; steht dort wieder das alte Datum, hilft ein zweiter Klick.
5. **root schreibt nur diese eine Datei.** Der Broker läuft mit `ProtectHome=tmpfs` und schreibt nie ins Home der Rollen-Kennung.
6. Der Weg über die Kopie für `CLAUDE_CODE_OAUTH_TOKEN` (Spec 061) bleibt unverändert; `pocket-run` wählt wie bisher, mit frischer voller Anmeldung also Remote Control.
