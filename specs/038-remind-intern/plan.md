# Plan Spec 038

- `host/bin/pocket-remind`: Option `--intern` in `cmd_add` (Feld `intern: true` nur wenn gesetzt). In `cmd_tick` neuer Schritt 2a vor dem gebündelten dringenden Auftrag: je fällige interne Erinnerung ein normaler Auftrag, danach `state=acked`, `n+1`, `next` wie bei Wiederholungen. Schritt 2 und damit die Rückfallkarte (Schritt 3, nur `state=due`) überspringen interne. `cmd_list` zeigt „intern“.
- Tests in `host/tests/test-remind.sh`.
- Doku: `docs/rollen.md` (Erinnerungen), Vorlage `host/templates/concierge/CLAUDE.md` (gilt für neue Rollen), arc42 Kapitel 6 Ablauf 7 (ein Satz), Devlog.
- Keine neue Abhängigkeit, kein neuer Dienst. Wirksam nach `pocket-update` (Skript wird installiert).
