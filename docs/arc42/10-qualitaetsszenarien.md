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
- Der Nutzer entzieht eine Freigabe oder drückt „Alles sperren“: Der nächste Aufruf der Rolle scheitert (Exit-Code 77), ohne dass etwas gesendet wird.
- Nach einem Neustart ist der Tresor versiegelt: Rollen bekommen sofort Exit-Code 75 statt zu hängen, der Concierge bekommt genau einen Hinweis und schickt die Karte „Broker entsperren“; nach dem Entsperren geht alles weiter.
- Nach einem Neustart entsperrt der Nutzer den Tresor vom Handy im Tailnet: Seite öffnen, Schlüssel aus dem Passwortmanager einfügen, fertig; keine weitere Anmeldung, im Protokoll steht `tailnet:<login>`.
- Frisch installierter Server, noch keine GitHub-Werte: Der Nutzer richtet den Broker im Tailnet ohne weitere Anmeldung ein; der öffentliche Eingang bleibt zu, bis die Datei `github-oauth` ausgeliefert ist.
- Funnel ist an, GitHub noch nicht eingerichtet: Aus dem Internet ist außer der Anmeldeseite „nicht eingerichtet“ nichts erreichbar (404).
- Der Broker fällt aus: Alle Rollen laufen weiter, nur `pocket-secret` meldet „Broker nicht erreichbar“ (Exit-Code 69).
- Ein Angreifer schickt über Funnel Anfragen mit gefälschtem `Tailscale-User-Login` an die Geräte-API: `tailscaled` löscht die Kopfzeile, die Anfrage gilt als öffentlich, Antwort 404. An `/broker/` ohne Sitzung: Weiterleitung zur Anmeldung bzw. 401; mit Gast-Sitzung 403; mit Sitzung des Eigentümers nur Lesen, Ändern 403 bis zum Step-up über GitHub (Spec 018).
- Jemand ruft von außen ohne Anmeldung eine beliebige Seite oder ein Asset einer Seite ab (`/<seite>/assets/…`, `/concierge/app.js`, `/broker/static/app.js`): 401, Weiterleitung oder 404, nie Inhalt (Integrationstest, Grundsatz aus Kapitel 2).
- Der Eigentümer entfernt ein Gast-Konto auf `/broker/`: Bei der nächsten Anfrage des Gasts antwortet die Frontdoor mit 401 bzw. leitet zur Anmeldung, ohne Neustart von pocket-server; die Sitzung des Eigentümers bleibt (Spec 017).
- Ein Gast mit Freigabe nur für eine Seite öffnet `/concierge/`: 403; die Startseite zeigt ihm nur seine Seite.
- Der Nutzer will H1 einschalten, `tailscale serve` zeigt noch auf TCP: `pocket-hardening check` nennt die fehlende Zonenbindung, sudo der Rollen bleibt unverändert, niemand wird ausgesperrt.
- Eine Rolle fragt eine privilegierte Aktion an und ändert danach einen Parameter: anderer Hash, neue Anfrage; ausgeführt wird nur, was der Nutzer wörtlich gesehen hat (Spec 016).
