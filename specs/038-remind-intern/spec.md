# Spec 038: Interne Erinnerung für den Concierge

**Status:** umgesetzt · **Bezug:** Spec 009 (Erinnerungen)

## Problem

Der Concierge kann nicht von selbst aufwachen. Wiederkehrende eigene Pflichten (z. B. „Abendkarte fällig“ um 18:30) vergisst er. `pocket-remind` taugt dafür nur halb: Eine fällige Erinnerung ist ein dringender Auftrag mit Kartenvorlage, und ohne Übernahme schickt der Timer nach 10 Minuten (bei Quota-Pause sofort) eine Rückfallkarte an die Geräte. Für eine interne Pflicht wäre das ein Wecker für den Nutzer.

## Anforderungen

- FR-1: `pocket-remind add --intern …` legt eine Erinnerung an, die nur den Concierge erreicht. Kombinierbar mit `--repeat` und `--ref`.
- FR-2: Ist sie fällig, geht je Erinnerung ein **normaler** (nicht dringender) Auftrag `kind: remind` an den Concierge, mit dem Text und dem Hinweis, dass kein Wecker und keine Karte nötig sind. Keine Kartenvorlage.
- FR-3: Nie eine Rückfallkarte, auch nicht bei Quota-Pause. Die Erinnerung gilt mit der Zustellung als übernommen (`acked`); Wiederholungen laufen wie bisher weiter.
- FR-4: Scheitert `pocket-inbox`, versucht es der nächste Lauf erneut.
- FR-5: `add` und `list` kennzeichnen sie mit „intern“.

## Annahmen

- Kleinste Lösung: eine Option an `pocket-remind`, kein eigener Timer, keine neue Datei. Bestehende Erinnerungen ohne Feld `intern` verhalten sich unverändert.
- Der Auftrag weckt den Concierge über den Watcher wie jeder Inbox-Auftrag; „normal“ reicht, weil es um Minuten nicht geht.
- Die tägliche Abendkarte richtet der Concierge selbst ein: `pocket-remind add --repeat daily --intern "18:30" "Abendkarte fällig"`.

## Erfolgskriterien

- SC-1: Test in `host/tests/test-remind.sh`: Zustellung getrennt vom dringenden Auftrag, ohne Kartenvorlage, keine Rückfallkarte nach der Frist, Wiederholung am Folgetag.
