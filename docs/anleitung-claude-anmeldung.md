# Anleitung: Claude-Anmeldung über den Broker (Spec 061, 062)

Die Rollen arbeiten mit deinem Claude-Abo. Bisher hing das an der Anmeldung der Rollen-Kennung in `~/.claude/.credentials.json`; die läuft nach einigen Wochen ab und ließ sich nur im Terminal erneuern. Jetzt verwaltet der Rechte-Broker ein langlebiges Token (ein Jahr) aus `claude setup-token`. Du erneuerst es auf der Seite `/broker/`, ohne Terminal.

Es gibt zwei Knöpfe:

- **Claude neu anmelden (volle Anmeldung, mit Remote Control)** (Spec 062): dasselbe wie `/login` im Terminal. Gilt etwa 30 Tage, die Rollen behalten Remote Control. Das ist der normale Weg.
- **Claude neu anmelden (nur Token, ohne Remote Control)** (Spec 061): ein Token für ein Jahr als Rückfall, falls die volle Anmeldung einmal abläuft.

## Volle Anmeldung (empfohlen, etwa alle 30 Tage)

1. `/broker/` öffnen, Bereich **Claude-Anmeldung**, **Claude neu anmelden (volle Anmeldung, mit Remote Control)** klicken. Der Broker startet dafür das offizielle `claude auth login`.
2. Auf den Link **Bei claude.ai anmelden** klicken, anmelden und den Zugriff erlauben.
3. Den angezeigten Code kopieren, auf `/broker/` einfügen und **Anmeldung abschließen** klicken.
4. Fertig. Oben steht „Claude-Anmeldung (voll): gültig bis <Datum>“. Die Rollen starten neu, sobald sie gerade nichts tun, und laufen dann mit Remote Control.

Was dabei passiert: Der Broker liest die neue Anmeldung aus seinem temporären Home und gibt sie über den Spool an root. root prüft sie noch einmal (nur bekannte Felder, Ende in der Zukunft) und ersetzt damit `~/.claude/.credentials.json` der Rollen-Kennung. Die vorige Datei bleibt als `~/.claude/.credentials.json.vorher` daneben liegen (genau eine). Der Broker selbst behält nur das Ablaufdatum und die Abo-Art und erinnert den Concierge 14 und 3 Tage vorher. Der Tresor muss dafür nicht entsperrt sein.

Vor dem ersten Mal kannst du prüfen, ob die heutige Datei zur Prüfung passt (gibt nur „in Ordnung“, Datum und Abo-Art aus, nie Werte):

```bash
python3 -I <repo>/host/lib/claude_credentials.py check ~/.claude/.credentials.json
```

Zurück zur vorigen Anmeldung: `mv ~/.claude/.credentials.json.vorher ~/.claude/.credentials.json` als Rollen-Kennung, dann die Rollen neu starten.

## Token (Rückfall, Spec 061)

### Was du brauchst

- Den Stand mit Spec 061 auf dem Server (`sudo pocket-update`).
- Den Broker mit entsperrtem Tresor ([Anleitung Broker](anleitung-broker.md)).
- Dein Claude-Konto mit Abo (Pro, Max, Team oder Enterprise).

### Anmelden (ohne Terminal)

1. `/broker/` öffnen, Bereich **Claude-Anmeldung**, **Claude neu anmelden (nur Token, ohne Remote Control)** klicken. Der Broker startet dafür das offizielle `claude setup-token`.
2. Auf den Link **Bei claude.ai anmelden** klicken (neues Fenster), anmelden und den Zugriff erlauben.
3. claude.ai zeigt einen Code. Ihn kopieren, auf `/broker/` in das Feld einfügen und **Anmeldung abschließen** klicken.
4. Fertig. Oben steht „Claude-Anmeldung gültig bis <Datum>“ (heute plus ein Jahr). Die Rollen starten neu, sobald sie gerade nichts tun, soweit sie das Token brauchen.

Der Vorgang bricht nach 10 Minuten ab. Ein falscher oder alter Code ergibt eine Meldung; dann noch einmal „Claude neu anmelden“.

### Token von Hand eintragen

Klappt die Anmeldung über die Seite nicht (zum Beispiel weil eine neue Version von Claude Code anders antwortet):

1. Auf einem eigenen Rechner mit Claude Code im Terminal `claude setup-token` ausführen und im Browser anmelden.
2. Das ausgegebene Token kopieren (beginnt mit `sk-ant-oat`).
3. Auf `/broker/` unter **Token von Hand eintragen** einfügen, optional das Ablaufdatum setzen (ohne Datum: heute plus 365 Tage), **Speichern**.

Das Datum lässt sich später mit **Nur Datum ändern** anpassen, ohne das Token noch einmal einzugeben. Ein API-Schlüssel (`sk-ant-api…`) wird abgelehnt: Er würde das Abo verdrängen und über die API abrechnen.

### Was dann passiert

- Das Token liegt im Tresor. Zusätzlich legt root eine geschützte Kopie ab (`/etc/pocket-concierge/credentials/claude-anmeldung.env`, nur für root lesbar), aus der systemd die Rollen startet. So starten sie auch nach einem Neustart des Servers, wenn der Tresor noch versiegelt ist.
- Laut Claude-Code-Doku gilt das Token vor der eigenen Anmeldung, kann aber **kein Remote Control**. Deshalb gilt: Solange die eigene Anmeldung der Rollen-Kennung noch länger als 4 Tage läuft, starten die Rollen wie bisher damit, mit Remote Control. Endet sie bald oder ist sie weg, starten sie mit dem Token, ohne Remote Control. Die Nachtwartung stellt rechtzeitig um.
- Remote Control wieder haben: auf `/broker/` die volle Anmeldung erneuern (oben); die Rollen starten danach von selbst neu. Die Frist stellst du mit `POCKET_CLAUDE_LOGIN_MARGIN_DAYS` in der Umgebung der Rollen ein (Standard 4).
- Die Triage der Eingangs-Queue (`claude -p`) nutzt das Token immer.
- 14 Tage und 3 Tage vor Ablauf und am Tag des Ablaufs erinnert der Broker den Concierge.

## Prüfen

- `pocket-broker status` bzw. `pocket-status`: Zeile `Claude:` mit „Anmeldung gültig bis …“, „läuft bald ab“, „ABGELAUFEN“ oder „nicht eingetragen“.
- `pocket-broker status`: Zeile `Claude:  Anmeldung (voll) gültig bis …` (aus der letzten Anmeldung über die Seite).
- `pocket-status`: Zeile `Claude-Anmeldung (voll): gültig bis …` direkt aus `~/.claude/.credentials.json`. Zeigt sie nach einer neuen Anmeldung wieder das alte Datum, hat eine Sitzung vor ihrem Neustart die alte Anmeldung zurückgeschrieben; dann noch einmal anmelden.
- `pocket-status`: Zeile `Anmeldung:` je Rolle, „eigene Anmeldung bis …“, „Token aus dem Broker (ohne Remote Control)“ oder „noch nicht erfasst (seit Update nicht neu gestartet)“.
- In einer Rollen-Sitzung zeigt `/status`, welche Anmeldung gerade gilt.

## Löschen

**Löschen** auf `/broker/` entfernt das Token aus dem Tresor und die Kopie. Rollen, die mit dem Token liefen, starten im Leerlauf neu und nutzen dann nur ihre eigene Anmeldung.

## Für Neugierige

- Der Broker startet `claude setup-token` unter seiner eigenen Kennung mit einem leeren, temporären Home, das danach gelöscht wird; die Anmeldung der Rollen-Kennung berührt er nie. Er sieht vom Home der Rollen-Kennung nur den Ordner mit den Versionen von Claude Code (`PKB_CLAUDE_BIN`, schreibgeschützt).
- Den Inhalt der Kopie baut root selbst: genau eine Zeile `CLAUDE_CODE_OAUTH_TOKEN=…`, nur mit erlaubten Zeichen. Eine andere Variable kann darüber nicht hineinkommen.
- Bei der vollen Anmeldung schreibt nur root ins Home der Rollen-Kennung, und auch root nur diese eine Datei, nachdem es die Rechte auf die Rollen-Kennung abgelegt hat. `~/.claude.json` (Kontodaten für die Anzeige) bleibt unverändert; meldest du dich mit einem anderen Konto an, warnt root im Journal.
- Hintergrund und Abwägung: [Spec 061](../specs/061-claude-anmeldung-broker/spec.md), [Spec 062](../specs/062-claude-login-broker/spec.md), ADR 86 und 87 in [Kapitel 9](arc42/09-architekturentscheidungen.md).
