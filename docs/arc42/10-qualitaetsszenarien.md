# 10. Qualitätsszenarien

> Teil der [Architektur nach arc42](README.md). Stand: Gesamtdurchgang 2026-11-30.

Die Szenarien sind nach den Qualitätszielen aus [Kapitel 1](01-einfuehrung-und-ziele.md#qualitätsziele) geordnet. Viele sind als Tests abgesichert (Spec und Testdatei stehen in der jeweiligen Spec); Szenarien zu Teilen hinter Schaltern gelten, sobald der Nutzer umgeschaltet hat.

## 1. Ablegen geht immer (und 5. Offline-Robustheit)

- Agent pausiert wegen leerer Quota, Nutzer spricht eine Idee ein: Quittung „abgelegt“ in < 2 s, Bearbeitung nach dem Reset.
- WLAN reißt bei Chunk 5 von 10 ab: Upload setzt bei Chunk 6 fort, keine Duplikate.
- Server neu gestartet: Queue und Verlauf bleiben erhalten, offene Einträge werden fortgesetzt.
- Erinnerung für 09:00, Quota-Pause aktiv: Der Nutzer bekommt spätestens 09:02 eine Erinnerungskarte vom Server, „In 1 Stunde“ wirkt sofort, ohne Modell.
- Server um 08:55 neu gestartet, Erinnerung für 09:00: Sie kommt trotzdem, nach einem längeren Ausfall als „verspätet“ mit dem ursprünglichen Zeitpunkt; keine geht verloren, keine kommt doppelt.
- Wochenlimit erreicht, Reset in drei Tagen: bis dahin kein einziger Weckversuch und keine neue Limit-Meldung; nach dem Reset kommt ein dringender Auftrag vor jedem normalen dran (Spec 003).
- Eine Rolle läuft mitten in einer Aufgabe ins Fünf-Stunden-Limit: Spätestens 5 Minuten nach dem Reset bekommt sie den Anstoß, weiterzumachen, auch ohne neuen Auftrag; nichts geht verloren.
- Eingangs-Queue umgeleitet (`queue`), Quota-Pause: Eine Spracheingabe ist in unter 1 s am Gerät als „Abgelegt“ quittiert; die Triage wartet, nichts geht an den Concierge, bis die Pause endet; danach kommt die Einordnung „Thema X, Platz n“ (Spec 024, Ablauf 3).
- Die Eingangs-Queue ist kurz nicht erreichbar: pocket-server nimmt den heutigen Weg über die Inbox, nichts geht verloren, `pocket-status` warnt (Spec 024).

## 2. Bedienbar ohne Sprache

- Nutzer hat nur die Brille: Er kann die Tagesthemen durchgehen und einen nächsten Schritt wählen, ohne zu sprechen.
- Der Nutzer tippt „Quota“: Er bekommt eine Karte mit Wochen-Stand (Quelle Statuszeile), Pause und Reset-Zeit und geschätzten Anteilen je Rolle, ohne dass ein Modell dafür arbeitet, wenn er die feste Karte ansieht.
- Nutzer drückt auf der Quittung „Parken“: Die Queue parkt sofort, ohne Concierge und ohne Quota, und schickt eine neue Fassung mit „Einreihen“ nur an dieses Gerät (Spec 025).
- Nutzer hakt auf dem Playdate ab: Web und Bilderrahmen zeigen den Eintrag sofort als vorgemerkt, auch wenn der Concierge in der Quota-Pause ist; die bestätigte Karte ersetzt die Vormerkung später (Spec 023, Ablauf 4).

## 3. Kontrollierte Werkzeuge und Zugang

- Agent will eine Mail senden: Ohne Bestätigung passiert nichts; der Aufruf steht im Protokoll.
- Eine Rolle lädt ein Bild zum Bilderrahmen-Dienst hoch: Das Bild kommt an, und eine Suche nach dem Token in allem, was die Rolle erreicht (Ausgaben, Arbeitsordner, Umgebung, Hinweise), findet nichts (Spec 005, Ende-zu-Ende-Test).
- Der Nutzer entzieht eine Freigabe oder drückt „Alles sperren“: Der nächste Aufruf der Rolle scheitert (Exit-Code 77), ohne dass etwas gesendet wird.
- Nach einem Neustart ist der Tresor versiegelt: Rollen bekommen sofort Exit-Code 75 statt zu hängen, der Concierge bekommt genau einen Hinweis und schickt die Karte „Broker entsperren“; nach dem Entsperren geht alles weiter.
- Nach einem Neustart entsperrt der Nutzer den Tresor vom Handy im Tailnet: Seite öffnen, Schlüssel aus dem Passwortmanager einfügen, fertig; keine weitere Anmeldung, im Protokoll steht `tailnet:<login>`.
- Frisch installierter Server, noch keine GitHub-Werte: Der Nutzer richtet den Broker im Tailnet ohne weitere Anmeldung ein; der öffentliche Eingang bleibt zu, bis die Datei `github-oauth` ausgeliefert ist.
- Funnel ist an, GitHub noch nicht eingerichtet: Aus dem Internet ist außer der Anmeldeseite „nicht eingerichtet“ nichts erreichbar (404).
- Der Broker fällt aus: Alle Rollen laufen weiter, nur `pocket-secret` meldet „Broker nicht erreichbar“ (Exit-Code 69).
- Ein Angreifer schickt über Funnel Anfragen mit gefälschtem `Tailscale-User-Login` an die Geräte-API: `tailscaled` löscht die Kopfzeile, die Anfrage gilt als öffentlich, Antwort 404. An `/broker/` ohne Sitzung: Weiterleitung zur Anmeldung bzw. 401; mit Gast-Sitzung 403; mit Sitzung des Eigentümers ansehen und ändern (Spec 034), gefälschte Kopfzeilen ändern weder Zone noch Akteur.
- Jemand ruft von außen ohne Anmeldung eine beliebige Seite oder ein Asset einer Seite ab (`/<seite>/assets/…`, `/concierge/app.js`, `/broker/static/app.js`): 401, Weiterleitung oder 404, nie Inhalt (Integrationstest, Grundsatz aus Kapitel 2).
- Der Eigentümer entfernt ein Gast-Konto auf `/broker/`: Bei der nächsten Anfrage des Gasts antwortet die Frontdoor mit 401 bzw. leitet zur Anmeldung, ohne Neustart von pocket-server; die Sitzung des Eigentümers bleibt (Spec 017).
- Ein Gast mit Freigabe nur für eine Seite öffnet `/concierge/`: 403; die Startseite zeigt ihm nur seine Seite.
- Der Nutzer will H1 einschalten, `tailscale serve` zeigt noch auf TCP: `pocket-hardening check` nennt die fehlende Zonenbindung, sudo der Rollen bleibt unverändert, niemand wird ausgesperrt.
- Eine Rolle fragt eine privilegierte Aktion an und ändert danach einen Parameter: anderer Hash, neue Anfrage; ausgeführt wird nur, was der Nutzer wörtlich gesehen hat (Spec 016).
- Eine Rolle ruft `gh pr merge` auf: Der Broker hält an, legt eine Freigabe-Anfrage an, gebunden an Repo, Operation und Kopf-Commit; nach der Freigabe geht genau dieser Merge, ein neuer Commit braucht eine neue Freigabe (Spec 022, Ablauf 12).
- Eine Rolle sucht nach der GitHub-Umstellung ein Token: `pocket-github inventur` und eine Suche in Home, Umgebung und Ausgaben finden keins; ohne Broker erreicht sie GitHub nur anonym (Spec 022).
- Eine vertrauliche Karte und ein Gerät mit Freigabe „offen“: Die Karte wird zurückgehalten, der Grund steht im Verlauf auf `/karten/`; senkt der Nutzer die Freigabe eines Geräts, verschwinden vertrauliche Karten dort sofort (Spec 023).
- Gestohlene GitHub-Sitzung des Eigentümers von außen: `/karten/` erlaubt nur ansehen und rechte-mindernde Änderungen, koppeln geht nur im Tailnet; im Broker reicht sie seit ADR 70 für alles (bewusste Entscheidung des Nutzers; Gegenmittel: abmelden, Sitzungen widerrufen, Zugang von außen abschalten; mit H1 von außen nur ansehen) (ADR 61, 70).

## 4. Anpassbar und robust gegen Fehler

- Neues E-Ink-Display: Anbindung mit einem neuen Adapter, ohne Änderung an Agent oder Queue.
- Agent liefert kaputtes JSON: Nutzer sieht eine lesbare Textansicht.
- Neue Rolle liefert einen neuen Kartentyp: Er ist auf allen Geräten zunächst AUS, bis der Nutzer ihn in der Matrix einschaltet (Spec 023).
- Der Nutzer schaltet zurück (`pocket-eingang-mode inbox`, `pocket-github-mode direkt`, `PDC_KARTEN_MODE=parallel`): Der alte Weg geht sofort wieder, ohne Datenverlust (Kapitel 8, Umschalten mit Probe und Rückweg).
