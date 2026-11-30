# 10. Qualitätsszenarien

> Teil der [Architektur nach arc42](README.md).

- Agent pausiert wegen leerer Quota, Nutzer spricht eine Idee ein: Quittung „abgelegt“ in < 2 s, Bearbeitung nach dem Reset.
- Nutzer hat nur die Brille: Er kann die Tagesthemen durchgehen und einen nächsten Schritt wählen, ohne zu sprechen.
- Neues E-Ink-Display: Anbindung mit einem neuen Adapter, ohne Änderung an Agent oder Queue.
- Agent will eine Mail senden: Ohne Bestätigung passiert nichts; der Aufruf steht im Protokoll.
- WLAN reißt bei Chunk 5 von 10 ab: Upload setzt bei Chunk 6 fort, keine Duplikate.
- Agent liefert kaputtes JSON: Nutzer sieht eine lesbare Textansicht.
- Server neu gestartet: Queue und Verlauf bleiben erhalten, offene Einträge werden fortgesetzt.
- Erinnerung für 09:00, Quota-Pause aktiv: Der Nutzer bekommt spätestens 09:02 eine Erinnerungskarte vom Server, „In 1 Stunde“ wirkt sofort, ohne Modell.
- Server um 08:55 neu gestartet, Erinnerung für 09:00: Sie kommt trotzdem, nach einem längeren Ausfall als „verspätet“ mit dem ursprünglichen Zeitpunkt; keine geht verloren, keine kommt doppelt.
- Wochenlimit erreicht, Reset in drei Tagen: bis dahin kein einziger Weckversuch und keine neue Limit-Meldung; nach dem Reset kommt ein dringender Auftrag vor jedem normalen dran (Spec 003).
- Eine Rolle läuft mitten in einer Aufgabe ins Fünf-Stunden-Limit: Spätestens 5 Minuten nach dem Reset bekommt sie den Anstoß, weiterzumachen, auch ohne neuen Auftrag; nichts geht verloren.
- Der Nutzer tippt „Quota“: Er bekommt eine Karte mit Wochen-Stand (Quelle Statuszeile), Pause und Reset-Zeit und geschätzten Anteilen je Rolle, ohne dass ein Modell dafür arbeitet, wenn er die feste Karte ansieht.
- Eine Rolle lädt ein Bild zum Bilderrahmen-Dienst hoch: Das Bild kommt an, und eine Suche nach dem Token in allem, was die Rolle erreicht (Ausgaben, Arbeitsordner, Umgebung, Hinweise), findet nichts (Spec 005, Ende-zu-Ende-Test).
- Der Nutzer entzieht eine Freigabe oder drückt „Alles sperren“: Der nächste Aufruf der Rolle scheitert, ohne dass etwas gesendet wird; kein Passkey nötig.
- Nach einem Neustart ist der Tresor versiegelt: Rollen bekommen sofort Exit-Code 75 statt zu hängen, der Concierge bekommt genau einen Hinweis und schickt die Karte „Broker entsperren“; nach dem Entsperren geht alles weiter.
- Der Broker fällt aus: Alle Rollen laufen weiter, nur `pocket-secret` meldet „Broker nicht erreichbar“ (Exit-Code 69).
