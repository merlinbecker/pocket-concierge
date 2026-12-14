# Feature Specification: Claude-Anmeldung über den Rechte-Broker

**Feature Branch**: `061-claude-anmeldung-broker`
**Created**: 2026-12-14
**Status**: gebaut (Einspielen mit `pocket-update` und erste Anmeldung auf `/broker/` stehen aus). Überholt [Spec 005, FR-004](../005-rechte-broker/spec.md).
**Input**: Auftrag des Nutzers vom 14.12. („jetzt bauen“, einsatzbereit vor dem 21.12.). Heute teilen sich alle Rollen die Anmeldung in `~/.claude/.credentials.json` der Rollen-Kennung; sie endet Ende Dezember. Künftig soll ein langlebiges Token aus `claude setup-token` (ein Jahr) gelten, gesetzt über `CLAUDE_CODE_OAUTH_TOKEN`. Ergänzung desselben Tages: Der Nutzer will kein Terminal öffnen. Auf `/broker/` gibt es deshalb „Claude neu anmelden“; der Broker startet dafür selbst das offizielle `claude setup-token`.

## Befund

1. **Vorrang laut Doku.** Claude Code wählt bei mehreren Anmeldungen in dieser Reihenfolge: Cloud-Anbieter, `ANTHROPIC_AUTH_TOKEN`, `ANTHROPIC_API_KEY`, `apiKeyHelper`, **`CLAUDE_CODE_OAUTH_TOKEN`**, Anthropic-Profile, zuletzt **die Abo-Anmeldung aus `/login`** (`~/.claude/.credentials.json`). Quelle: <https://code.claude.com/docs/en/authentication>, Abschnitt „Authentication precedence“ (abgerufen 2026-12-14). Ist die Variable gesetzt, gewinnt sie also gegen `.credentials.json`. Ein gesetzter `ANTHROPIC_API_KEY` würde beide verdrängen und über die API abrechnen; er wird deshalb nie gesetzt.
2. **Grenze des Tokens.** Dieselbe Seite, Abschnitt „Generate a long-lived token“: Das Token gilt ein Jahr und braucht ein Abo. Es „can't establish Remote Control sessions or fetch claude.ai connectors. MCP servers you configure locally still work.“ Die Rollen laufen heute mit `claude --remote-control <rolle>`. Mit dem Token allein ginge Remote Control verloren.
3. **Ablauf der heutigen Anmeldung.** `claude auth status --json` nennt `loginExpiresAt` (das spätere Ende), `--text` zeigt „Sign-in ends: between A and B“; A liegt drei Tage vor B (gesehen mit Version 2.1.346). Mit gesetzter Variable meldet `claude auth status` `authMethod: "oauth_token"` und `loginExpiresAt: null`.
4. **`claude setup-token` ohne Terminal.** Ausprobiert mit Version 2.1.346 in einem Pseudo-Terminal mit eigenem, leerem `HOME` (ohne die Anmeldung abzuschließen): Das Programm braucht ein TTY (Ink-Oberfläche), versucht einen Browser zu öffnen, zeigt dann „Browser didn't open? Use the url below to sign in“, die Adresse `https://claude.ai/oauth/authorize?…` (zusätzlich als OSC-8-Link) und „Paste code here if prompted >“. Ein Code mit Zeilenende wird angenommen; ein falscher Code ergibt „OAuth error: That code wasn't accepted …“ und „Press Enter to retry“. Das Token speichert es laut Doku nirgends, es druckt es nur aus. Anfragen des Terminals (Hintergrundfarbe, Geräteattribute) müssen nicht beantwortet werden.
5. **Quota.** `pocket-quota` liest keine `.credentials.json`; es liest Limit-Meldungen im Verlauf, das Terminal und die Prozentwerte der Statuszeile (`rate_limits`). Kein Skript in `host/` liest `.credentials.json`.

## User Scenarios & Testing

### User Story 1 – Anmelden ohne Terminal (P1)

Der Nutzer öffnet `/broker/`, klickt „Claude neu anmelden“, folgt dem Link zu claude.ai, bestätigt, kopiert den angezeigten Code zurück in die Seite. Der Broker legt das Token in den Tresor, schreibt die geschützte Kopie für den Rollenstart und lässt die Rollen geordnet neu starten. Die Seite zeigt „Claude-Anmeldung gültig bis <Datum>“.

**Acceptance**: Mit einem nachgebauten `claude` (Testskript mit denselben Ausgaben): Link erscheint, Code wird an den Prozess gegeben, Token landet im Tresor (nicht in Protokoll, Antwort, Hinweis, Statusdatei), Spool-Marke `claude-anmeldung` liegt im Ausgang, Ablauf = heute + 365 Tage, Prozess ist beendet, das temporäre `HOME` ist weg. Falscher Code → Fehlermeldung des Programms auf der Seite, nichts gespeichert. Zeitgrenze → Prozess beendet.

### User Story 2 – Token von Hand eintragen (P2, Rückfall)

Der Nutzer hat ein Token aus `claude setup-token` auf einem eigenen Rechner. Er fügt es auf `/broker/` ein, optional mit Ablaufdatum. Ohne Datum gilt heute + 365 Tage.

**Acceptance**: Eintragen, Ersetzen, nur das Datum ändern (ohne das Token neu einzugeben, wie Spec 056) und Löschen. Ein API-Schlüssel (`sk-ant-api…`) wird abgelehnt.

### User Story 3 – Rollen starten auch bei versiegeltem Tresor (P1)

Nach einem Reboot ist OpenBao versiegelt. Die Rollen starten trotzdem, weil `pocket-role@.service` die geschützte Kopie als `EnvironmentFile=-` liest, die root abgelegt hat.

**Acceptance**: Spool legt `/etc/pocket-concierge/credentials/claude-anmeldung.env` (root, 0600) an, Inhalt genau eine Zeile `CLAUDE_CODE_OAUTH_TOKEN=…`; ungültiger Inhalt wird verworfen. Löschen entfernt die Datei. Die Unit hat `EnvironmentFile=-…`.

### User Story 4 – Remote Control bleibt (P1)

Solange die Abo-Anmeldung der Rollen-Kennung noch länger als `POCKET_CLAUDE_LOGIN_MARGIN_DAYS` (4) gilt, startet `pocket-run` die Rolle wie bisher mit Remote Control und nimmt die Variable aus der Umgebung. Endet sie bald oder fehlt sie, startet die Rolle mit dem Token und ohne Remote Control. Die Nachtwartung stellt Rollen, deren Anmeldung in die Frist läuft, im Leerlauf um.

**Acceptance**: Test von `pocket-run` mit nachgebautem `claude`: gültige Anmeldung → `--remote-control`, Variable entfernt, Zustand `login <ts>`; Anmeldung endet in 2 Tagen → Token, ohne `--remote-control`, Zustand `token`. `pocket-maintenance run` startet eine Rolle mit `login` kurz vor Ende neu, wenn die Kopie existiert.

### User Story 5 – Erinnerung und Status (P2)

Der Broker erinnert den Concierge 14 und 3 Tage vor Ablauf und am Tag des Ablaufs, je einmal. `pocket-broker status`, `pocket-status` und `/broker/` zeigen „Claude-Anmeldung gültig bis <Datum>“, „läuft bald ab“, „abgelaufen“ oder „nicht eingetragen“; `pocket-status` zeigt je Rolle, womit sie angemeldet ist.

### Edge Cases

- Tresor versiegelt beim Eintragen → Fehler `sealed`, keine Datei.
- Zweiter Klick auf „Claude neu anmelden“ während ein Vorgang läuft → derselbe Vorgang (kein zweiter Prozess).
- `claude` nicht gefunden oder nicht ausführbar → klare Meldung, Rückfall „von Hand eintragen“.
- Ausgabe des Programms ändert sich (neue Version) → kein Link bzw. kein Token erkannt → Fehlermeldung und Rückfall; Token wird nie geraten.
- Spool verarbeitet Token-Datei und Neustart in einem Lauf; Neustart nur im Leerlauf (Spec 059), höchstens `RETRIES × DELAY`, sonst beim nächsten Start.
- Löschen bei laufenden Rollen mit Token → Neustart im Leerlauf, danach `.credentials.json`.

## Requirements

### Functional Requirements

- **FR-001**: Der Broker MUSS die Claude-Anmeldung verwalten: Token nur im Tresor (Name `claude-anmeldung`, reserviert), Ablaufdatum, Zeitpunkt der letzten Änderung und Herkunft (`anmeldung` oder `eingetragen`) in seiner Datenbank. Er ist die Quelle der Wahrheit, aber NICHT die Laufzeitquelle der Rollen.
- **FR-002**: Eintragen, Ersetzen, Datum ändern und Löschen NUR über die Seite `/broker/` mit denselben Rechten wie andere Geheimnisse (Tailnet; von außen nur der Eigentümer, mit H1 von außen nur ansehen). Rollen haben keinen Zugang (kein Freigabe-Modus, keine Rollen-Schnittstelle).
- **FR-003**: Der Wert DARF nie in Protokoll, Journal, Hinweisen, Antworten, Statusdatei, Inboxen oder Repos erscheinen. Ein Wert mit Präfix `sk-ant-api` wird abgelehnt.
- **FR-004**: Bei Eintragen/Ersetzen MUSS der Broker eine Spool-Marke `claude-anmeldung` mit dem Token ablegen; root (`pocket-broker spool`) prüft den Inhalt (nur `A–Z a–z 0–9 _ - .`, 20–1000 Zeichen) und schreibt `/etc/pocket-concierge/credentials/claude-anmeldung.env` (root:root, 0600) mit genau `CLAUDE_CODE_OAUTH_TOKEN=<token>`. Löschen legt `claude-anmeldung.delete` ab und entfernt die Datei.
- **FR-005**: Danach MUSS root die Rollen geordnet neu starten lassen: `pocket-maintenance restart-idle --anmeldung <alle Rollen>` als eigene Unit (wie Spec 059); neu gestartet werden nur Rollen, die mit dem Token laufen oder deren Anmeldung in die Frist fällt. Die Eingangs-Queue (`claude -p` für die Triage) bekommt die Datei ebenfalls und wird mit `try-restart` neu gestartet.
- **FR-006**: `pocket-role@.service` und `pocket-eingang.service` MÜSSEN die Datei mit `EnvironmentFile=-` lesen (ohne Datei starten sie wie bisher). `ANTHROPIC_API_KEY` wird nirgends gesetzt.
- **FR-007**: `pocket-run` MUSS bei gesetzter Variable prüfen, ob die Abo-Anmeldung noch länger als die Frist gilt (`claude auth status --json` ohne die Variable, Feld `loginExpiresAt`); dann Variable entfernen und mit `--remote-control` starten, sonst mit Token ohne `--remote-control`. Ergebnis in `~/.local/state/pocket-concierge/auth-<rolle>` (`login <epoch>` bzw. `token`).
- **FR-008**: `pocket-maintenance run` MUSS Rollen mit `login <epoch>` neu starten (im Leerlauf, wie Versionswechsel), wenn das Ende in die Frist fällt und die Kopie existiert.
- **FR-009**: „Claude neu anmelden“: Der Broker startet das offizielle, unveränderte `claude setup-token` (Pfad `PKB_CLAUDE_BIN`, Datei oder Ordner `versions/`, dann die höchste Version) in einem Pseudo-Terminal als eigene Kennung `pocket-broker` mit eigenem temporärem `HOME`/`CLAUDE_CONFIG_DIR` (0700, danach gelöscht), schlanker Umgebung ohne `ANTHROPIC_*`, zeigt den Link, nimmt den Code von der Seite an, liest das Token aus der Ausgabe (`sk-ant-oat…`), speichert es wie FR-004 und beendet den Prozess. Höchstens ein Vorgang gleichzeitig, Zeitgrenze 10 Minuten, Abbrechen jederzeit. Der Ausgabepuffer wird nach dem Lesen überschrieben und verworfen; Ausgaben des Programms erscheinen auf der Seite nur als bereinigte Fehlermeldung ohne Token-Muster. Der Broker baut den OAuth-Ablauf von Claude Code nicht nach.
- **FR-010**: Erinnerungen an den Concierge über den bestehenden Hinweisweg (`notify`) bei ≤ 14 Tagen, ≤ 3 Tagen und nach Ablauf, je Stufe einmal; neues Token oder neues Datum setzt das zurück.
- **FR-011**: Status ohne Wert: `status.json` des Brokers enthält `claude: {state, expires, days, source, updated}`; `pocket-broker status` und `pocket-status` zeigen eine Zeile, `/broker/` einen Bereich „Claude-Anmeldung“; `pocket-status` zeigt je Rolle `Abo-Anmeldung` oder `Token`.

### Key Entities

- **Claude-Anmeldung**: Token (Tresor), `claude_expires`, `claude_updated`, `claude_source`, `claude_reminded` (Zustand des Brokers).
- **Geschützte Kopie**: `/etc/pocket-concierge/credentials/claude-anmeldung.env`.
- **Anmeldevorgang**: Prozess, Link, Zustand (`wartet-auf-code`, `prueft`, `fertig`, `fehler`), Start, Zeitgrenze; nur im Speicher.

## Success Criteria

- **SC-001**: Nach einem Reboot mit versiegeltem Tresor starten alle Rollen; mit ausgelaufener Abo-Anmeldung arbeiten sie mit dem Token weiter.
- **SC-002**: Der Nutzer erneuert die Anmeldung ohne Terminal in unter 2 Minuten.
- **SC-003**: Kein Testlauf findet das Token in Protokoll, Hinweisen, Statusdatei, Antworten oder Journal-Ausgaben.

## Annahmen

1. Das Token aus `setup-token` gilt 365 Tage ab Erzeugung (Doku: „one-year“). Beim Eintragen von Hand ohne Datum gilt heute + 365 Tage; der Nutzer kann das Datum ohne neues Token ändern.
2. Remote Control ist dem Nutzer wichtiger als ein einheitlicher Weg. Deshalb ist das Token ein Rückfall für die interaktiven Rollen, solange die Abo-Anmeldung gilt; für `claude -p` (Triage) gilt es immer. Wer Remote Control behalten will, meldet die Rollen-Kennung vor Ablauf neu an (`/login`); ohne das laufen die Rollen ab dem Ende der Frist mit Token und ohne Remote Control. Diese Abwägung entscheidet der Nutzer; die Frist ist einstellbar.
3. Die Statuszeile liefert `rate_limits` auch mit dem Token (Abo-Token). Fehlen sie, arbeitet `pocket-quota` mit den beiden anderen Quellen weiter (Limit-Meldung, Terminal); nur die Warnstufen nach Prozent fallen dann aus. Das wird nach dem Einspielen geprüft.
4. Der Broker darf zu `claude.ai` und den Anmeldediensten von Anthropic ins Netz (wie heute zu anderen Diensten). Das Binary liegt im Home der Rollen-Kennung; die Broker-Unit bekommt nur diesen Ordner lesend (`ProtectHome=tmpfs` + `BindReadOnlyPaths=-…/.local/share/claude/versions`).
5. Die Ausgabe von `setup-token` ist nicht dokumentiert. Der Broker erkennt Link und Token über Muster; ändert sich die Ausgabe, schlägt die Anmeldung sichtbar fehl, und es bleibt „von Hand eintragen“.
6. Spec 005 FR-004 stammt aus der Sorge, dass der Broker die Anmeldung „weiterreicht“. Die neue Regel: Der Broker verwaltet und erinnert, root liefert eine Kopie für den Start aus; Rollen bekommen das Token nur als Umgebung ihrer eigenen Sitzung, also genau das, was sie heute über `.credentials.json` ohnehin haben.
