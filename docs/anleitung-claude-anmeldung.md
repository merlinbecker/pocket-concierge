# Anleitung: Claude-Anmeldung über den Broker (Spec 061)

Die Rollen arbeiten mit deinem Claude-Abo. Bisher hing das an der Anmeldung der Rollen-Kennung in `~/.claude/.credentials.json`; die läuft nach einigen Wochen ab und ließ sich nur im Terminal erneuern. Jetzt verwaltet der Rechte-Broker ein langlebiges Token (ein Jahr) aus `claude setup-token`. Du erneuerst es auf der Seite `/broker/`, ohne Terminal.

## Was du brauchst

- Den Stand mit Spec 061 auf dem Server (`sudo pocket-update`).
- Den Broker mit entsperrtem Tresor ([Anleitung Broker](anleitung-broker.md)).
- Dein Claude-Konto mit Abo (Pro, Max, Team oder Enterprise).

## Anmelden (ohne Terminal)

1. `/broker/` öffnen, Bereich **Claude-Anmeldung**, **Claude neu anmelden** klicken. Der Broker startet dafür das offizielle `claude setup-token`.
2. Auf den Link **Bei claude.ai anmelden** klicken (neues Fenster), anmelden und den Zugriff erlauben.
3. claude.ai zeigt einen Code. Ihn kopieren, auf `/broker/` in das Feld einfügen und **Anmeldung abschließen** klicken.
4. Fertig. Oben steht „Claude-Anmeldung gültig bis <Datum>“ (heute plus ein Jahr). Die Rollen starten neu, sobald sie gerade nichts tun, soweit sie das Token brauchen.

Der Vorgang bricht nach 10 Minuten ab. Ein falscher oder alter Code ergibt eine Meldung; dann noch einmal „Claude neu anmelden“.

## Rückfall: Token von Hand eintragen

Klappt die Anmeldung über die Seite nicht (zum Beispiel weil eine neue Version von Claude Code anders antwortet):

1. Auf einem eigenen Rechner mit Claude Code im Terminal `claude setup-token` ausführen und im Browser anmelden.
2. Das ausgegebene Token kopieren (beginnt mit `sk-ant-oat`).
3. Auf `/broker/` unter **Token von Hand eintragen** einfügen, optional das Ablaufdatum setzen (ohne Datum: heute plus 365 Tage), **Speichern**.

Das Datum lässt sich später mit **Nur Datum ändern** anpassen, ohne das Token noch einmal einzugeben. Ein API-Schlüssel (`sk-ant-api…`) wird abgelehnt: Er würde das Abo verdrängen und über die API abrechnen.

## Was dann passiert

- Das Token liegt im Tresor. Zusätzlich legt root eine geschützte Kopie ab (`/etc/pocket-concierge/credentials/claude-anmeldung.env`, nur für root lesbar), aus der systemd die Rollen startet. So starten sie auch nach einem Neustart des Servers, wenn der Tresor noch versiegelt ist.
- Laut Claude-Code-Doku gilt das Token vor der eigenen Anmeldung, kann aber **kein Remote Control**. Deshalb gilt: Solange die eigene Anmeldung der Rollen-Kennung noch länger als 4 Tage läuft, starten die Rollen wie bisher damit, mit Remote Control. Endet sie bald oder ist sie weg, starten sie mit dem Token, ohne Remote Control. Die Nachtwartung stellt rechtzeitig um.
- Remote Control wieder haben: in einer Rollen-Sitzung `/login` ausführen (Terminal) oder `claude auth login`; nach dem nächsten Neustart der Rolle gilt wieder die eigene Anmeldung. Die Frist stellst du mit `POCKET_CLAUDE_LOGIN_MARGIN_DAYS` in der Umgebung der Rollen ein (Standard 4).
- Die Triage der Eingangs-Queue (`claude -p`) nutzt das Token immer.
- 14 Tage und 3 Tage vor Ablauf und am Tag des Ablaufs erinnert der Broker den Concierge.

## Prüfen

- `pocket-broker status` bzw. `pocket-status`: Zeile `Claude:` mit „Anmeldung gültig bis …“, „läuft bald ab“, „ABGELAUFEN“ oder „nicht eingetragen“.
- `pocket-status`: Zeile `Anmeldung:` je Rolle, „eigene Anmeldung bis …“ oder „Token aus dem Broker (ohne Remote Control)“.
- In einer Rollen-Sitzung zeigt `/status`, welche Anmeldung gerade gilt.

## Löschen

**Löschen** auf `/broker/` entfernt das Token aus dem Tresor und die Kopie. Rollen, die mit dem Token liefen, starten im Leerlauf neu und nutzen dann nur ihre eigene Anmeldung.

## Für Neugierige

- Der Broker startet `claude setup-token` unter seiner eigenen Kennung mit einem leeren, temporären Home, das danach gelöscht wird; die Anmeldung der Rollen-Kennung berührt er nie. Er sieht vom Home der Rollen-Kennung nur den Ordner mit den Versionen von Claude Code (`PKB_CLAUDE_BIN`, schreibgeschützt).
- Den Inhalt der Kopie baut root selbst: genau eine Zeile `CLAUDE_CODE_OAUTH_TOKEN=…`, nur mit erlaubten Zeichen. Eine andere Variable kann darüber nicht hineinkommen.
- Hintergrund und Abwägung: [Spec 061](../specs/061-claude-anmeldung-broker/spec.md), ADR 86 in [Kapitel 9](arc42/09-architekturentscheidungen.md).
