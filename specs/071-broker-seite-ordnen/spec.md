# Feature Specification: Broker-Seite neu ordnen

**Feature Branch**: `071-broker-seite-ordnen`
**Created**: 2026-12-22
**Status**: gebaut (Einspielen mit `pocket-update` steht aus)
**Input**: Wunsch des Nutzers: Die Seite `/broker/` ist unübersichtlich. Gewünscht sind eine Startansicht „Übersicht“ mit Menü, je Bereich eine eigene Ansicht mit eigener Adresse, Protokolle in einem eigenen Menüpunkt (neueste zuerst, seitenweise, filterbar), ein Aussehen wie Ant Design, eine bedienbare Ansicht auf dem Telefon (auch auf einem kleinen Klapphandy) und verständliche Regeln je Operation mit Schaltern. Entschieden: keine Bibliothek (kein antd, kein React), keine Build-Kette.

## User Scenarios & Testing

### User Story 1 – Übersicht und Menü (P1)

Der Nutzer öffnet `/broker/` und sieht die Übersicht: Zustand des Tresors, Zahl der offenen Anfragen und Freigaben, Warnungen und Abläufe (Claude-Anmeldung, GitHub-Token, MCP-Dienste, bald ablaufende Freigaben, Verkettung des Protokolls). Ein Menü links (auf dem Telefon hinter einem Menüknopf) führt zu den Bereichen. Jede Ansicht hat eine eigene Adresse (`#/github/repos` usw.), Zurück im Browser funktioniert.

**Acceptance**: Im Browser jede Ansicht bei 360, 412 und 1280 Pixel Breite ansehen (Bildschirmfotos nur lokal, nicht im Repo).

### User Story 2 – Offene Anfragen mit einem Tipp (P1)

Oben in der Kopfleiste steht immer ein Knopf mit der Zahl der offenen Anfragen (Geheimnisse, GitHub-Freigaben, Repo-Anfragen, privilegierte Aktionen, MCP-Verbindungsvorschläge). Ein Tipp führt zur Ansicht „Anfragen“, in der alle offenen Anfragen stehen und entschieden werden können.

### User Story 3 – Protokoll an einem Ort (P1)

Der Menüpunkt „Protokoll“ zeigt die Ereignisse des Brokers, neueste zuerst, 50 je Seite mit „Weitere laden“, filterbar nach Bereich (GitHub, MCP, Claude, privilegierte Aktionen, Geheimnisse und Freigaben, Webseiten-Konten, Tresor und Betrieb) und nach Rolle bzw. Identität (als Akteur oder Ziel). Daneben als Reiter die erledigten GitHub-Anfragen (bisher „Letzte GitHub-Anfragen“, jetzt seitenweise und nach Identität filterbar) und die erledigten privilegierten Aktionen (bisher „Letzte Aktionen“).

**Acceptance** (`pytest -q broker/tests/test_web_protokoll.py`): Cursor `before`, Bereich, Identität, alte Aufrufe unverändert, Schutz wie der bisherige Endpunkt (ohne Zone 404, fremder Login 403, nicht am Rollen-Socket).

### User Story 4 – Regeln je Operation verständlich (P1)

Die Ansicht „GitHub → Regeln“ zeigt je Operation einen Schalter: aus = „jedes Mal fragen“, an = „dauerhaft erlaubt, bis du es zurückstellst“. Merge, Auto-Merge, Releases und Tags stehen oben. Ein Hinweis sagt sichtbar, dass jede Regel für alle Rollen in allen ihren Repos gilt. Geänderte Regeln sind als „geändert“ markiert (Standard steht daneben). Force-Push, Löschen, nicht prüfbare Pushes und unbekannte schreibende Aufrufe zeigen „immer fragen“ ohne Schalter. Default-Branch und Workflow-Dateien bleiben je Repo („Repos je Rolle“).

### User Story 5 – Telefon (P2)

Unter 900 Pixel Breite klappt das Menü ein (Menüknopf), unter 640 Pixel werden Tabellen zu Karten (je Zeile eine Karte mit Beschriftung je Feld). Tippflächen sind mindestens 40 Pixel hoch. Bei 360 Pixel Breite läuft nichts seitlich aus der Seite.

### User Story 6 – Repos je Rolle auf dem Telefon (P2, Nachtrag 2026-12-22)

Das Feld „Für“ (Sammel- und Einzel-Eintrag) ist eine Auswahl mit lesbaren Namen („Rolle bau-beispiel“, „Dienst pocket-server“); frei tippen nur über die letzte Option „Andere …“, die ein Textfeld zeigt. Die Liste kommt aus dem schon geladenen Zustand: alle Rollen aus `PKB_ROLES` (`state.roles`, auch ohne Einträge), Dienste aus `PKB_DELIVER_TARGETS` (`state.services`) und jede Identität, die in Repos, Freigaben, Anfragen (Geheimnisse, GitHub, privilegiert) oder MCP-Vorschlägen vorkommt. Ein Dienst, der weder Auslieferungsziel ist noch irgendwo vorkommt, fehlt und geht über „Andere …“. Der Server prüft die Identität wie bisher. Auf dem Telefon (unter 640 px) stehen eingetragene Repos als kompakte Liste, eine Zeile je Repo mit Name, Rolle, Zustand und Default-Branch-Regel; Profil, Regeln und „Entfernen“ erst nach Tippen auf die Zeile (`details`/`summary`, per Tastatur bedienbar, aufgeklappte Zeilen bleiben beim Neuladen offen). Angefragte Repos stehen oben, immer offen, farbig, mit „Bestätigen“ und „Ablehnen“. Am PC bleibt die Tabelle. „Ein Repo eintragen“ ist eingeklappt.

### Edge Cases

- **Alte Links** mit Ankern (`#github`, `#mcp`, `#claude`, `#priv`, `#webaccounts`, `#setup`, `#unseal`, `#statusbar`, `#requests`, `#grants`, `#secrets`, `#audit`, `#gh-rules`, `#gh-done`, `#gh-bulk-box` …) führen in die passende neue Ansicht; die Rückkehr vom MCP-Dienst (`/broker/?mcp=verbunden#mcp`) landet in „MCP-Dienste“.
- **Tresor versiegelt oder nicht eingerichtet**: Einrichten bzw. Entsperren steht über jeder Ansicht, nicht nur in einer.
- **Mit Härtung H1 von außen**: Die Seite zeigt wie bisher, dass nur Ansehen geht; der Server lehnt Änderungen ab (unverändert).
- **Unbekannte Adresse** (`#/gibtsnicht`): Übersicht.
- **Neuladen alle 30 Sekunden** setzt das seitenweise geladene Protokoll nicht zurück; es lädt nur beim Öffnen der Ansicht, beim Filtern und über „Neu laden“.

## Requirements

- **FR-001**: Eine Seite mit Ansichten über Hash-Adressen (`#/uebersicht`, `#/anfragen`, `#/github/repos`, `#/github/regeln`, `#/github/token`, `#/mcp`, `#/claude`, `#/freigaben`, `#/protokoll`, `#/protokoll/github`, `#/protokoll/priv`, `#/tresor`). Der Server liefert weiter nur `/broker/`.
- **FR-002**: Keine Funktion geht verloren (Inventur unten). Keine Änderung an Anmeldung, Rechten, bestehenden Endpunkten und ihren Prüfungen.
- **FR-003**: `GET /broker/api/audit` nimmt zusätzlich `before` (Eintrags-ID, nur ältere), `area` und `identity` an und liefert `next_before` (ID für die nächste Seite oder `null`). Ohne die neuen Parameter antwortet er wie bisher. Unbekannter Bereich: 400.
- **FR-004**: Neu `GET /broker/api/github/requests` (nur lesen) mit `before`, `limit` (höchstens 200, Standard 50) und `identity`: erledigte GitHub-Anfragen, neueste zuerst, mit `next_before`. Geschützt wie `/api/audit` (gleiche Middleware), nicht am Rollen-Socket.
- **FR-005**: Aussehen nach Mustern von Ant Design (Farbe `#1677ff`, Radius 6 Pixel, Abstände im 8-Pixel-Raster, Systemschrift, helles Layout mit Menü links, Karten, Tabellen, Tags, Schalter, Formulare mit Beschriftung oben) aus eigenem CSS und reinem JavaScript. Nichts von fremden Servern, keine Inline-Skripte oder -Stile, Content-Security-Policy unverändert, keine neue Abhängigkeit.
- **FR-006**: Regeln je Operation als Schalter; Abbildung auf die bestehende API `POST /broker/api/github/rules {op, klass}`: an = `arbeiten`, aus = `freigabe`; entspricht der neue Wert dem Standard, schickt die Seite `standard` (wie bisher). Regeln und Standards bleiben unverändert.
- **FR-007**: Bestehende Schutzmechanismen der Seite bleiben: CSRF-Kopfzeile bei jedem ändernden Aufruf, Meldung bei 401/403, Hinweis auf H1, Werte von Geheimnissen gehen nur hinaus, Schlüssel wird nur einmal angezeigt (kein Neuladen, solange er sichtbar ist).

## Inventur der bisherigen Seite (alle Funktionen, neuer Ort)

| # | Bisher | Neu | ✔ |
|---|--------|-----|---|
| 1 | Statusleiste: Tresor-Zustand, „ALLES GESPERRT“, Anmeldung (Tailnet/GitHub, H1-Hinweis) | Kopfleiste (Tag Tresor, Tag gesperrt), Übersicht (Karte Tresor), „Tresor und Zugang“ | ✔ |
| 2 | „Alles sperren“, „Sperre aufheben“ | „Tresor und Zugang“, Karte Tresor; Übersicht verlinkt bei Sperre | ✔ |
| 3 | Meldungsleiste (mitlaufend), Meldung am Formular | Meldungsleiste unter der Kopfleiste (mitlaufend), Meldung am Formular | ✔ |
| 4 | Einrichtung: OpenBao initialisieren, Schlüssel einmal zeigen, Kontrolle, „Gesichert“ | über jeder Ansicht, solange nötig | ✔ |
| 5 | Tresor entsperren (Unseal-Formular) | über jeder Ansicht, solange versiegelt | ✔ |
| 6 | Privilegierte Aktionen: offene Karten (einmal, Zeitspanne, Ablehnen, argv, Diffstat, Hash, Zweck) | „Anfragen“ | ✔ |
| 7 | Privilegierte Aktionen: Freigaben für eine Zeitspanne (Entziehen) | „Geheimnisse und Freigaben“ | ✔ |
| 8 | Privilegierte Aktionen: Letzte Aktionen (Zustand, Exit, Ausgabe) | „Protokoll“ → Reiter „Privilegierte Aktionen“ | ✔ |
| 9 | Claude: Zustand voll und Token, „neu anmelden“ (voll/Token), Link, Code, Abbrechen | „Claude-Anmeldung“ | ✔ |
| 10 | Claude: von Hand (Token, Datum, Speichern, nur Datum, Löschen) | „Claude-Anmeldung“ | ✔ |
| 11 | GitHub: Zustand (Token, Konto, Ablauf, Repos, Probe) | „GitHub → Token“ und Kopf von „GitHub → Repos je Rolle“; Ablauf/Probe als Warnung in der Übersicht | ✔ |
| 12 | GitHub: Rotationshinweis, „Altes PAT widerrufen“ | „GitHub → Token“; Hinweis auch in der Übersicht | ✔ |
| 13 | GitHub: offene Freigaben (Freigeben, Ablehnen) | „Anfragen“ | ✔ |
| 14 | GitHub: Repos je Rolle (Tabelle, Profil/Default/Workflow ändern, Bestätigen, Ablehnen, Entfernen) | „GitHub → Repos je Rolle“ (Telefon: kompakte Liste, Einstellungen nach Tippen); angefragte Repos zusätzlich in „Anfragen“ | ✔ |
| 15 | GitHub: Einzel-Eintrag mit „Vorschläge aus dem PAT“ | „GitHub → Repos je Rolle“, Karte „Ein Repo eintragen“ (eingeklappt, „Für“ als Auswahl) | ✔ |
| 16 | GitHub: Mehrere Repos auf einmal (laden, alle, keine, Liste, Regeln, Alle eintragen, Ergebnis) | „GitHub → Repos je Rolle“, Karte „Mehrere Repos auf einmal eintragen“ | ✔ |
| 17 | GitHub: Token eintragen/ersetzen, Prüfen | „GitHub → Token“ | ✔ |
| 18 | GitHub: Regeln je Operation | „GitHub → Regeln“ (Schalter) | ✔ |
| 19 | GitHub: Letzte GitHub-Anfragen | „Protokoll“ → Reiter „GitHub-Anfragen“ (seitenweise, Filter) | ✔ |
| 20 | MCP: Vorschlagskarten (Verbinden mit Freigaben, Dauer, Ablehnen) | „Anfragen“ | ✔ |
| 21 | MCP: Dienste (Verbinden, Neu anmelden, Neu verbinden, Prüfen, Trennen), Verbinden mit Vorlage, Rückleitung von Hand, Freigaben mit Werkzeugen | „MCP-Dienste“ | ✔ |
| 22 | MCP: Meldung nach Rückkehr vom Dienst | unverändert, landet in „MCP-Dienste“ | ✔ |
| 23 | Offene Anfragen für Geheimnisse (Dauer, Freigeben, Ablehnen); Zeile MCP-Vorschlag mit „Öffnen“ | „Anfragen“; die Zeile „Öffnen“ entfällt, weil die Vorschlagskarte jetzt in derselben Ansicht steht; „MCP-Dienste“ verweist mit einem Hinweis dorthin | ✔ |
| 24 | Aktive Freigaben (Entziehen, Verlängern), Freigabe direkt anlegen | „Geheimnisse und Freigaben“ | ✔ |
| 25 | Geheimnisse (Bearbeiten, Löschen), HTTP-Zugang (Vorlage Mistral, gleich freigeben, Bearbeiten, Abbrechen), Dienst-Zugang (Vorlage, Felder, ersetzen) | „Geheimnisse und Freigaben“ | ✔ |
| 26 | Webseite: GitHub-Konten (Tabelle, Seiten speichern, Eigentümer, Entfernen, Auflösen, Hinzufügen, Altlast-Hinweis) | „Tresor und Zugang“ | ✔ |
| 27 | Protokoll: Verkettung, Filter wer/Geheimnis/Ereignis, Tabelle | „Protokoll“ → Reiter „Ereignisse“ (zusätzlich Bereich, Identität, seitenweise); Verkettung auch in der Übersicht | ✔ |
| 28 | Neuladen alle 30 Sekunden (nur sichtbar, nicht während der Schlüsselanzeige) | unverändert | ✔ |
| 29 | Link „Startseite“ | Kopfleiste und Menü | ✔ |

## Annahmen

- Der Menüpunkt „Einstellungen/Tresor“ aus dem Vorschlag heißt „Tresor und Zugang“, weil er Tresor, Sperre und die GitHub-Konten der Webseite enthält; andere Einstellungen hat die Seite nicht.
- Angefragte Repos (`angefragt`) zählen als offene Anfrage, weil der Nutzer sie bestätigen muss.
- „Bald ablaufend“ heißt für Freigaben: innerhalb von 3 Tagen.
- Die Bereiche im Protokoll ergeben sich aus dem Präfix des Ereignisses (`github…`, `mcp-…`, `claude-…`, `priv-…`, `webkonto-…`; Geheimnisse und Freigaben: `geheimnis-…`, `anfrage…`, `freigabe…`, `nutzung`, `ausgeliefert`); alles andere ist „Tresor und Betrieb“.
