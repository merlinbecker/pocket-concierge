# Feature Specification: Architektur-UI für die Repos der Bau-Rolle, Diagramme mit PlantUML C4

> **Status:** teilweise umgesetzt · Stand 2026-12-01  
> Phasen 0–4 sind gebaut und in Betrieb; Phase 5 (Status aus GitHub, Broker-Route, Unteragenten) ist zurückgestellt.

**Feature Branch**: `main`

**Created**: 2026-11-30

**Status**: Freigegeben mit Entscheidungen des Nutzers (2026-11-30, siehe Clarifications). Phasen 0–4 in Umsetzung, Phase 5 (Status aus GitHub, Broker-Route, Unteragenten) zurückgestellt. Aufgaben: [tasks.md](tasks.md). Plan: [plan.md](plan.md), Recherche: [research.md](research.md), Datenmodell: [data-model.md](data-model.md), Schnittstellen: [contracts/](contracts/).

**Input**: Auftrag des Nutzers vom 2026-11-30: Eine Architektur-UI als Teil von Pocket Concierge, gepflegt von der Bau-Rolle, als Frontdoor-Seite (z. B. `/architektur/`) hinter dem Login wie alle Seiten (Zone `public`: Tailnet-Identität bzw. GitHub-Login). Menüpunkt je Repository, das die Bau-Rolle bearbeitet; neue kommen automatisch dazu, ohne konkrete Repo-Namen oder private Pfade im öffentlichen Repo. Je Repo: Spec-Übersicht (abgeschlossene Specs kurz mit was, warum, wann; offene mit Phase und offenen Fragen) und das arc42 des Repos gerendert, ein Kapitel je Markdown-Datei, mit Diagrammen. Oben laufende Aktionen (Unteragenten, offene PRs, Deploys) und nötige Freigaben (Deploy-Approve, Broker-Anfragen, privilegierte Aktionen, Merges) mit Link; kein Token im Browser. UI mit Übersicht (Seitenleiste, Suche, Kapitelnavigation, Statusplaketten), 2–3 Wege vergleichen, Wahl im ADR begründen; Abhängigkeiten sparsam, alles lokal, kein CDN. Regel des Nutzers für **alle** Repos, in jeder Verfassung: Spec Kit und arc42 (ein Kapitel je Markdown-Datei), alle Grafiken mit PlantUML und C4-PlantUML, optimiert auf DIN A4 hochkant, Fokus auf das Warum; bestehende Mermaid-Diagramme werden umgestellt; Rendering in der CI bzw. beim Bau der Seite ohne fremden Online-Renderer; C4-PlantUML als lokale Kopie; Lizenzen prüfen. Sichtbar nur Inhalte aus Repos plus Statusdaten, nie Geheimnisse oder Inbox-Inhalte.

Baut auf: Spec 005 (Rechte-Broker, Rollen-Schnittstelle, `pocket-secret http`), Spec 011 (Frontdoor, `pocket-site`), Spec 015 (GitHub-Login), Spec 016 (H1, privilegierte Aktionen), Spec 018 (Zonen, Standard `public`).

## Clarifications

### Session 2026-11-30 (Entscheidungen des Nutzers)

- Q: SVGs einchecken? → A: **Nein.** Diagramme stehen nur als PlantUML-Code im Markdown, als ```` ```plantuml ````-Blöcke direkt in den Kapiteln, nicht als eigene `.puml`-Dateien und nie als SVG im Repo. Gerendert wird nur beim Bau der Seite auf dem Server (Generator) und zur Prüfung in der CI. Die CI prüft Syntax bzw. Renderbarkeit, das Format DIN A4 hochkant (höchstens 800 × 1200 px) und dass kein Mermaid mehr vorkommt. Auf GitHub erscheint der Quelltext.
- Q: Sequenzdiagramme verdichten? → A: **Ja**, auf 8–10 Abläufe, die das Warum zeigen.
- Q: Java und Graphviz auf dem Server? → A: **Ja.** `setup-host.sh` installiert sie, dazu `plantuml.jar` in der MIT-Variante mit festgelegter Version und SHA-256.
- Q: Lese-Token und Status aus GitHub (Phase 5)? → A: **Jetzt nicht bauen.** Der Nutzer klärt ein Konzept, nach dem GitHub-Aktionen nur über den Broker laufen, als Fähigkeit statt Geheimnis. Kein Lese-Token. Die Kästen „Laufend“ und „Freigaben nötig“ erscheinen vorerst mit lokalen Quellen (laufendes `pocket-update`, offene Anfragen aus dem Status des Brokers) und dem Hinweis „GitHub-Status folgt“.

### Session 2026-11-30 (Annahmen der Bau-Rolle, keine Rückfragen gestellt)

- Q: Welche Repos erscheinen? → A: Alle Git-Checkouts in den Arbeitsverzeichnissen der Rollen vom Typ `bauen` (`POCKET_CONCIERGE_ROLE_TYPES`), eine Ebene tief (`<rollen>/<rolle>/<repo>/.git`). Eine optionale Datei `/etc/pocket-concierge/architektur.conf` kann Pfade ergänzen, ausschließen oder Titel setzen. `projekte.md` der Bau-Rolle wird nicht gelesen (privates Format).
- Q: Welcher Stand eines Repos wird gezeigt? → A: Der zuletzt **committete** Stand des aktuellen Zweigs im lokalen Checkout (`HEAD`), gelesen über `git`, nie Arbeitskopie oder ungetrackte Dateien. Zweig und Commit stehen auf der Seite. Kein `git fetch` durch den Generator.
- Q: Wann gilt eine Spec als abgeschlossen? → A: Wenn ihr `**Status**:` mit „Gebaut“, „Abgeschlossen“, „Erledigt“ oder „Done“ beginnt, oder wenn `tasks.md` existiert und alle Aufgaben abgehakt sind. Sonst offen mit abgeleiteter Phase (siehe FR-011).
- Q: Wie oft wird aktualisiert? → A: Inhalte der Repos, sobald sich `HEAD` ändert (Prüfung jede Minute, Neubau nur bei Änderung); Statusdaten jede Minute, GitHub höchstens alle 5 Minuten je Repo.
- Q: Wer sieht die Seite? → A: Jeder angemeldete Nutzer mit Recht auf die Seite `architektur` (Zone `public`, Gastkonten nur mit Seitenauswahl). Private Repos erscheinen mit; das ist gewollt, weil die Seite hinter dem Login liegt (siehe Annahmen).
- Q: Gilt die Diagramm-Regel auch für Sequenzen und Zustände? → A: Ja, alle Grafiken in PlantUML. Strukturen als C4 (Kontext, Container, Komponente, Verteilung), Abläufe als C4-Dynamic bzw. C4-Sequenz, Zustandsautomaten als PlantUML-Zustandsdiagramm mit dem gemeinsamen Stil. Mermaid ist danach in keinem Repo mehr erlaubt.
- Q: Wo liegen die Diagrammquellen? → A: ~~Je Diagramm eine `.puml` mit eingechecktem SVG~~, ersetzt durch die Entscheidung des Nutzers oben: nur ```` ```plantuml ````-Blöcke im Markdown.

## User Scenarios & Testing *(mandatory)*

### User Story 1 – Repos im Menü, automatisch (Priority: P1)

Der Nutzer öffnet `/architektur/` und sieht in der Seitenleiste je Repo der Bau-Rolle einen Menüpunkt. Klont die Bau-Rolle ein neues Repo in ihr Arbeitsverzeichnis, erscheint es beim nächsten Lauf ohne Konfiguration.

**Why this priority**: Ohne Repo-Liste gibt es nichts zu zeigen; die Automatik ist der Kern des Wunsches.

**Independent Test**: Generator-Test mit Attrappen-Rollenverzeichnis (zwei Rollen, eine vom Typ `bauen` mit drei Repos, eine Nicht-Repo-Ablage, ein `inbox/`) erzeugt genau drei Menüpunkte.

**Acceptance Scenarios**:

1. **Given** eine Rolle vom Typ `bauen` mit den Checkouts `<repo-a>` und `<repo-b>`, **When** der Generator läuft, **Then** zeigt das Menü beide, alphabetisch oder in der Reihenfolge aus `architektur.conf`.
2. **Given** ein neuer Checkout `<repo-c>`, **When** der nächste Lauf kommt, **Then** erscheint er ohne weitere Schritte.
3. **Given** ein Unterordner ohne `.git` (z. B. `inbox/`), **Then** erscheint er nie.
4. **Given** `architektur.conf` schließt `<repo-b>` aus, **Then** fehlt es im Menü.

### User Story 2 – Spec-Übersicht je Repo (Priority: P1)

Je Repo eine Seite „Specs“: offene Specs oben mit Phasen-Plakette (specify, plan, tasks, implement *k/n*) und ihren offenen Fragen bzw. Clarifications; abgeschlossene darunter kompakt mit was, warum, wann.

**Why this priority**: Der Nutzer will auf einen Blick sehen, was in Arbeit ist und wo er entscheiden muss.

**Independent Test**: Generator-Test mit Beispiel-Specs in allen Phasen.

**Acceptance Scenarios**:

1. **Given** eine Spec nur mit `spec.md`, **Then** Plakette „specify“.
2. **Given** `spec.md` und `plan.md`, **Then** „plan“.
3. **Given** `tasks.md` ohne abgehakte Aufgabe, **Then** „tasks“; mit 7 von 20 abgehakt, **Then** „implement 7/20“.
4. **Given** `**Status**: Gebaut (2026-11-30)`, **Then** steht die Spec unter „Abgeschlossen“ mit Titel, einem Satz Warum (aus `**Input**` bzw. erstem Absatz) und Datum.
5. **Given** eine offene Spec mit `[NEEDS CLARIFICATION: …]`-Markern, Abschnitt „Offene Fragen“ oder unbeantworteten Clarifications, **Then** werden diese Fragen unter der Spec aufgelistet und die Plakette zeigt ihre Zahl.

### User Story 3 – arc42 gerendert, mit Diagrammen (Priority: P1)

Je Repo ein Bereich „Architektur“: jedes arc42-Kapitel (eine Markdown-Datei) als eigene Seite mit Kapitelnavigation (Inhaltsverzeichnis der Überschriften, vor/zurück) und den Diagrammen als Bild, damit der Nutzer reviewen und mit dem Concierge darüber sprechen kann.

**Independent Test**: Generator-Test mit einem arc42-Ordner aus drei Kapiteln, einer Tabelle, einem relativen Link, einem PlantUML-SVG und einem Mermaid-Block (Übergang).

**Acceptance Scenarios**:

1. **Given** `docs/arc42/05-bausteinsicht.md`, **Then** gibt es eine Seite „5 Bausteinsicht“ mit Überschriften-Navigation.
2. **Given** das Kapitel bindet `diagramme/kontext.svg` ein, **Then** wird das SVG angezeigt, anklickbar in voller Größe.
3. **Given** ein relativer Link auf ein anderes Kapitel oder eine Spec, **Then** führt er innerhalb der UI dorthin; Links auf andere Repo-Dateien führen zur Datei auf GitHub (falls `origin` auf GitHub zeigt), sonst sind sie Text.
4. **Given** ein noch nicht migrierter ```` ```mermaid ````-Block, **Then** erscheint er als Code mit der Plakette „Diagramm nicht migriert“ (kein Mermaid-JS im Browser).
5. **Given** ein Repo ohne `docs/arc42/`, **Then** zeigt die Seite „kein arc42“ als Hinweis statt eines Fehlers.

### User Story 4 – Laufend und Freigaben auf der Startseite (Priority: P2)

Die Startseite der Architektur-UI zeigt oben zwei Kästen: **Laufend** (Unteragenten der Bau-Rolle, offene PRs, laufende Deploys und `pocket-update`) und **Freigaben nötig** (wartende Deploy-Approvals, offene Broker-Anfragen, privilegierte Aktionen, PRs, die auf Merge warten), jeweils mit Link zum Ort der Handlung (PR bzw. Workflow-Lauf auf GitHub, `/broker/`). Die Seite selbst gibt nichts frei.

**Why this priority**: Wertvoll, aber die Seite nützt auch ohne Status; braucht ein neues Lese-Token und eine kleine Broker-Erweiterung.

**Independent Test**: Sammler-Test mit Attrappen: GitHub-Antworten über eine `pocket-secret`-Attrappe, Broker-Rollenschnittstelle als Test-Socket, Aktivitätsdateien im Temp-Ordner; erwartetes `status.json`.

**Acceptance Scenarios**:

1. **Given** die Bau-Rolle hat einen Unteragenten für `<repo-a>` gemeldet, **Then** steht er unter „Laufend“ mit Repo, Spec, Phase und Startzeit; ohne Lebenszeichen seit 2 Stunden mit Plakette „veraltet“.
2. **Given** ein Workflow-Lauf wartet auf eine Umgebungsfreigabe, **Then** steht er unter „Freigaben nötig“ mit Link zum Lauf.
3. **Given** eine offene Broker-Anfrage oder privilegierte Aktion, **Then** stehen Art, Rolle, Alter und ein Link auf `/broker/`, ohne Zweck-Text und ohne Werte.
4. **Given** ein PR ist nicht Entwurf und seine Checks sind grün, **Then** steht er unter „Freigaben nötig: Merge“; mit laufenden Checks unter „Laufend“.
5. **Given** das Lese-Token fehlt oder GitHub ist nicht erreichbar, **Then** zeigt der Kasten „GitHub-Status nicht verfügbar“ mit Grund; der Rest funktioniert.
6. **Given** der Browser, **Then** enthält keine Antwort und keine Datei der Seite ein Token oder einen Geheimniswert.

### User Story 5 – Übersicht wie in einer Docs-Oberfläche (Priority: P2)

Seitenleiste (Repos, darunter „Specs“ und die arc42-Kapitel), Suche über alle Repos (Titel, Überschriften, Text), Statusplaketten, helles und dunkles Farbschema, lesbar auf dem Telefon.

**Independent Test**: Suchindex-Test (Treffer für ein Wort aus einem Kapitel und einer Spec), Lighthouse-freie Prüfung: Seite ohne externe Ressource (alle URLs relativ), CSP ohne `unsafe-inline` für Skripte.

**Acceptance Scenarios**:

1. **Given** ein Suchwort, **Then** listet die Suche Treffer aus allen Repos mit Repo, Seite und Ausschnitt, ohne Serveranfrage.
2. **Given** ein Telefon (360 px), **Then** klappt die Seitenleiste ein, nichts scrollt seitlich außer Tabellen und Diagrammen in ihrem Kasten.

### User Story 6 – Diagramm-Regel in diesem Repo umgesetzt (Priority: P1)

Die Verfassung dieses Repos verankert die Regel des Nutzers. Alle Mermaid-Diagramme in `docs/` sind auf PlantUML mit C4-PlantUML umgestellt, aufgeräumt und auf DIN A4 hochkant optimiert; die CI rendert sie lokal (Java, `plantuml.jar`, Graphviz) und prüft Syntax, Aktualität der SVGs und Seitengröße.

**Why this priority**: Regel des Nutzers für alle Repos; ohne sie zeigt die UI Code statt Bilder.

**Independent Test**: CI-Lauf „Docs“ grün; kein Mermaid-Block in einer Markdown-Datei des Repos; jeder ```` ```plantuml ````-Block rendert und passt auf DIN A4 hochkant.

**Acceptance Scenarios**:

1. **Given** ein ```` ```plantuml ````-Block mit Syntaxfehler, **Then** scheitert die CI mit Datei und Zeile.
2. **Given** ein Diagramm breiter oder höher als DIN A4 hochkant (Kapitel „Seitengröße“ in research.md), **Then** scheitert die CI mit Größe und Grenze.
3. **Given** ein `!include` auf eine URL, **Then** scheitert die CI (nur die lokale Kopie von C4-PlantUML ist erlaubt).

### User Story 7 – Nachziehen in den anderen Repos (Priority: P3)

Für jedes andere Repo der Bau-Rolle entsteht später eine eigene kleine Spec im jeweiligen Repo: Verfassung ergänzen, arc42 je Kapitel als Datei (falls nicht vorhanden), Diagramme migrieren, CI-Render. Diese Spec beschreibt nur den Ablauf (plan.md, Abschnitt „Andere Repos“).

### Edge Cases

- Repo ohne `specs/` oder ohne Spec Kit: Seite „Specs“ zeigt „kein Spec Kit“.
- Spec-Ordner ohne `spec.md` (nur Notizen): als „unvollständig“ gelistet.
- Zwei Rollen vom Typ `bauen` mit demselben Repo-Namen: Menüpunkt mit Rollenpräfix, URL-Schlüssel eindeutig (`<rolle>--<repo>`).
- Repo-Name mit Sonderzeichen: URL-Schlüssel nur `[a-z0-9-]`, sonst übersprungen mit Warnung im Journal.
- Riesige Datei (> 1 MB Markdown) oder Repo mit Tausenden Specs: Datei übersprungen mit Hinweis; Specs werden alle gelistet, Text im Suchindex gekürzt.
- Kaputte `.puml` beim Bau auf dem Server: Bild fehlt, Plakette „Diagramm fehlerhaft“, restliche Seite wird gebaut.
- Markdown mit eingebettetem HTML oder `javascript:`-Link: HTML wird als Text ausgegeben, gefährliche Links entfernt.
- SVG aus einem Repo mit Skript: wird nur per `<img>` eingebunden, Skripte laufen dort nicht; CSP verbietet sie zusätzlich.
- Checkout mitten in einem Rebase oder ohne Commit: Repo mit Plakette „kein lesbarer Stand“, letzter gebauter Stand bleibt.
- Aktivitätsdatei einer Rolle kaputt oder fremd geschrieben: Eintrag verworfen, Hinweis im Journal.
- Rollen-Arbeitsverzeichnis nicht lesbar (Härtung H1 mit getrennten Kennungen): betroffene Repos fehlen, Hinweis im Journal (Annahme, siehe unten).

## Requirements *(mandatory)*

### Functional Requirements

**Entdeckung**

- **FR-001**: Der Generator findet Repos als Unterordner mit `.git` in den Arbeitsverzeichnissen aller Rollen vom Typ `bauen` (eine Ebene tief). Keine Repo-Namen oder Pfade stehen im Code oder in Vorlagen.
- **FR-002**: Optional ergänzt `/etc/pocket-concierge/architektur.conf` (Format in [contracts/architektur-conf.md](contracts/architektur-conf.md)) Pfade außerhalb der Rollen, schließt Repos aus, setzt Titel und Reihenfolge. Ohne Datei gilt allein die Entdeckung.
- **FR-003**: Gelesen wird nur der committete Stand an `HEAD` (`git ls-tree`/`git show`), beschränkt auf Markdown unter `docs/arc42/` und `specs/*/` (Spec, Plan, Recherche, Aufgaben, Datenmodell, Schnittstellen, Checklisten), Bilder, die ein arc42-Kapitel einbindet, und `origin`-URL, Zweig, Commit, Commit-Datum. Andere Dateien des Repos werden nie gelesen.

**Specs**

- **FR-010**: Je Spec-Ordner `specs/NNN-name/`: Nummer, Titel (erste Überschrift ohne „Feature Specification:“), Status-Zeile, Datum „Created“, Datum des letzten Commits im Ordner.
- **FR-011**: Phase: `specify` (nur `spec.md`), `plan` (`plan.md` vorhanden), `tasks` (`tasks.md` ohne abgehakte Aufgabe), `implement k/n` (Aufgaben `- [x]` bzw. `- [ ]` gezählt), `abgeschlossen` (Status-Zeile oder alle Aufgaben abgehakt, siehe Clarifications).
- **FR-012**: Offene Fragen einer offenen Spec: `[NEEDS CLARIFICATION: …]`-Marker, Einträge unter Überschriften „Offene Fragen“ bzw. „Open Questions“ und Clarifications ohne Antwort (`Q:` ohne `→ A:`). Annahmen (`Q: … → A: …`) erscheinen eingeklappt.
- **FR-013**: Abgeschlossene Specs: eine Zeile je Spec mit Titel, Warum (erster Satz aus `**Input**`, sonst erster Absatz, höchstens 200 Zeichen), Wann (Datum aus der Status-Zeile, sonst letzter Commit), Link auf die volle Spec in der UI.
- **FR-014**: Jede Spec ist als gerenderte Seite (spec, plan, research, tasks) in der UI lesbar.

**arc42**

- **FR-020**: Jede Markdown-Datei in `docs/arc42/` ist ein Kapitel, sortiert nach Dateiname; `README.md` ist die Einstiegsseite des Bereichs.
- **FR-021**: Rendering mit CommonMark plus Tabellen; rohes HTML wird als Text ausgegeben; Links nur `http(s)`, `mailto` und relativ; Überschriften bekommen Anker.
- **FR-022**: Bilder: eingebundene `.svg`/`.png`/`.jpg`/`.gif`/`.webp` aus dem Repo (höchstens 2 MB) werden kopiert und per `<img>` angezeigt. Diagramme selbst liegen nicht als Bild im Repo (Entscheidung des Nutzers).
- **FR-023**: ```` ```plantuml ````-Blöcke werden beim Bau lokal gerendert (gleiche Werkzeugkette wie die CI, Cache nach Prüfsumme), fehlerhafte mit Plakette „Diagramm fehlerhaft“, ohne Renderer mit „Diagramm nicht gerendert“ und Quelltext; ```` ```mermaid ````-Blöcke nur als Code mit Plakette „nicht migriert“.

**Status**

*Zurückgestellt (Entscheidung des Nutzers 2026-11-30): FR-031 bis FR-033 werden erst nach dem Konzept „GitHub nur über den Broker, als Fähigkeit“ gebaut. Bis dahin gelten FR-030, FR-034 und FR-036 mit lokalen Quellen: `status.json` schreibt der Bau-Dienst jede Minute (laufendes `pocket-update`, Zahl offener Anfragen aus `/run/pocket-broker/status.json`), GitHub erscheint als „Status folgt“.*

- **FR-030**: Ein Sammler schreibt jede Minute `status.json` ([contracts/status-json.md](contracts/status-json.md)) neben die Seite; die Startseite lädt es per `fetch` und aktualisiert sich jede Minute.
- **FR-031**: GitHub: je Repo mit GitHub-`origin` offene PRs (Entwurf, Checks, Review-Status), laufende Workflow-Läufe, Läufe mit Status `waiting` und ihre wartenden Umgebungen. Zugriff nur serverseitig über `pocket-secret http` mit einem Lese-Token im Broker (Geheimnis `github-lesen`, Identität `dienst:pocket-architektur`, unbefristete Freigabe durch den Nutzer). Höchstens eine Abfragerunde je Repo alle 5 Minuten, ETags werden genutzt.
- **FR-032**: Broker: neue lesende Route der Rollen-Schnittstelle `GET /v1/pending` ([contracts/broker-pending.md](contracts/broker-pending.md)), nur für `dienst:pocket-architektur`, mit Zahl und Metadaten offener Geheimnis-Anfragen und privilegierter Anfragen (ID, Art bzw. Aktion, Identität, Alter), ohne Zweck-Text, Parameter oder Werte.
- **FR-033**: Unteragenten: Rollen melden laufende Arbeit über `pocket-activity start|beat|done` ([contracts/activity.md](contracts/activity.md)); die Datei liegt im Arbeitsverzeichnis der Rolle (`.pocket/activity.json`, nicht in einem Repo). Die Vorlage der Bau-Rolle bindet das über Claude-Code-Hooks für Unteragenten ein, manuell geht es immer.
- **FR-034**: Lokal: läuft `pocket-update` (Prozess `setup-host.sh` bzw. Sperre des Wartungsfensters), steht es unter „Laufend“; offene Anfragen und privilegierte Anfragen aus dem Status des Brokers (nur Zahlen) unter „Freigaben nötig“ mit Link auf `/broker/`.
- **FR-035**: „Freigaben nötig“ verlinkt immer auf den Ort der Freigabe (GitHub bzw. `/broker/`); die Architektur-UI hat keine schreibenden Aktionen.
- **FR-036**: Fällt eine Quelle aus, zeigt ihr Kasten Zeitpunkt der letzten erfolgreichen Abfrage und den Grund; andere Quellen sind nicht betroffen.

**UI**

- **FR-040**: Statische Seiten unter `/architektur/`, angemeldet über `pocket-site add architektur --static <ausgabe> --title "Architektur" --no-spa` (Zone `public`) durch `setup-host.sh`, idempotent.
- **FR-041**: Seitenleiste mit Repos, je Repo „Übersicht“, „Specs“, „Architektur“ mit Kapiteln; Kapitelnavigation (Inhalt der Seite, vor/zurück); Statusplaketten (Phase, offene Fragen, Diagramm-Hinweise, Repo-Zweig).
- **FR-042**: Suche im Browser über einen beim Bau erzeugten Index (JSON), ohne Bibliothek.
- **FR-043**: Keine externen Ressourcen: kein CDN, keine Web-Fonts von außen, alle Skripte und Stile als Dateien der Seite; CSP der Seite `default-src 'self'; img-src 'self' data:; object-src 'none'; base-uri 'none'; frame-ancestors 'none'`.
- **FR-044**: Ohne JavaScript bleibt alles lesbar außer Suche und Live-Status.

**Sicherheit und Datenschutz**

- **FR-050**: Sichtbar sind nur Inhalte aus den Repos (FR-003) und Statusdaten (FR-031–FR-034). Nie Geheimnisse, Tokens, Inbox-Inhalte, `stand.md`, `projekte.md` oder Dateien außerhalb der Repos.
- **FR-051**: Private Repos erscheinen mit, nur hinter dem Login (Zone `public` mit Anmeldung, nie ohne). Wer Gastkonten die Seite `architektur` gibt, gibt ihnen alle Repos; das steht in der Hilfe von `pocket-site` bzw. in `docs/rollen.md`.
- **FR-052**: Der Generator läuft als eigener systemd-Dienst unter der Kennung des Pocket-Benutzers ohne Netz (`IPAddressDeny=any`, `PrivateNetwork=yes` für den Bau; der Sammler braucht nur die Unix-Sockets des Brokers), mit `ProtectSystem=strict` und Schreibrecht nur auf das Ausgabeverzeichnis.
- **FR-053**: PlantUML läuft beim Bau mit dem Sicherheitsprofil, das nur lokale Includes aus dem Repo und der C4-Kopie erlaubt (`PLANTUML_SECURITY_PROFILE=ALLOWLIST`, keine URLs).

**Diagramm-Regel und Verfassung (dieses Repo)**

- **FR-060**: Verfassung 1.2.0 (MINOR) mit neuem Prinzip VIII „Spec Kit, arc42 und Diagramme“: Spec Kit; arc42 mit einer Markdown-Datei je Kapitel; alle Grafiken als PlantUML mit C4-PlantUML (lokale Kopie), optimiert auf DIN A4 hochkant, Fokus auf das Warum statt Implementierungsdetails; gerendert lokal in CI bzw. beim Bau, nie über einen fremden Online-Renderer; kein Mermaid. `CLAUDE.md` wird angeglichen.
- **FR-061**: Werkzeugkette im Repo: `tools/plantuml/` mit einem Werkzeug für Prüfen und Rendern (`pumldoc.py`: findet ```` ```plantuml ````-Blöcke in Markdown, rendert sie lokal, prüft Syntax, Seitengröße, erlaubte Includes und meldet Mermaid), gemeinsamem Stil (`stil.puml`) und der lokalen Kopie von C4-PlantUML samt `LICENSE` und Versionsangabe. Die Version von `plantuml.jar` ist mit SHA-256 festgelegt (`plantuml.lock`).
- **FR-062**: Alle Mermaid-Diagramme des Repos (34 in arc42, je eines in `vision.md`, `rollen.md`, `bootstrap.md`, `README.md` und drei in älteren Specs) werden auf PlantUML umgestellt; dabei wird zusammengefasst, wo Diagramme dasselbe Warum zeigen, die Sequenzen in Kapitel 6 auf 8–10 Abläufe.
- **FR-063**: Neue CI „Docs“ (`.github/workflows/docs.yml`): Java und Graphviz aus apt, `plantuml.jar` geladen und gegen Version und SHA-256 geprüft, rendert alle ```` ```plantuml ````-Blöcke, prüft wie FR-061 (A4 hochkant, kein Mermaid) und den Generator (pytest), shellcheck der Werkzeuge.
- **FR-064**: Die Vorlage der Bau-Rolle (`host/templates/bauen/CLAUDE.md`) nennt die Regel für alle Repos; bestehende `CLAUDE.md`-Dateien auf dem Server werden nicht angepasst.

### Key Entities

- **Repo-Eintrag**: Schlüssel, Titel, Pfad (nur serverseitig), Rolle, `origin`, Zweig, Commit, Commit-Datum.
- **Spec-Eintrag**: Nummer, Name, Titel, Status-Zeile, Phase, Fortschritt k/n, offene Fragen, Warum, Wann.
- **Kapitel**: Datei, Nummer, Titel, Überschriften, Diagramme.
- **Diagramm**: Quelle `.puml`, SVG, Prüfsumme, Größe, Zustand (aktuell, veraltet, fehlerhaft, nicht migriert).
- **Aktivität**: Rolle, ID, Repo, Spec, Phase, Text (kurz), Start, letztes Lebenszeichen.
- **Status**: Erzeugt-Zeitpunkt, Quellen mit Zustand, Laufend-Liste, Freigaben-Liste.

Details in [data-model.md](data-model.md).

## Success Criteria *(mandatory)*

- **SC-001**: Ein neues Repo der Bau-Rolle erscheint innerhalb von 2 Minuten nach dem Klonen ohne Handgriff in der UI.
- **SC-002**: Der Nutzer findet in unter 30 Sekunden heraus, welche Specs eines Repos offen sind, in welcher Phase und mit welchen offenen Fragen.
- **SC-003**: Jedes arc42-Diagramm dieses Repos ist als Bild lesbar, ausgedruckt auf DIN A4 hochkant ohne Verkleinerung unter 8 pt Schrift.
- **SC-004**: Keine Datei der Seite und keine Antwort an den Browser enthält ein Token, einen Geheimniswert oder Inbox-Inhalte (automatisierte Prüfung im Test mit Attrappen-Geheimnissen).
- **SC-005**: Die Seite lädt keine Ressource von einem fremden Host (Test: alle URLs in HTML, CSS und JS relativ).
- **SC-006**: Neue Abhängigkeiten auf dem Server sind nur Distributionspakete (Python-Markdown-Parser, Java-Laufzeit, Graphviz) plus eine festgelegte `plantuml.jar` mit Prüfsumme.
- **SC-007**: Alle bestehenden Tests bleiben grün; kein Mermaid-Block in einer Markdown-Datei des Repos (Prüfung in der CI).

## Annahmen

- **Private Repos**: Die UI zeigt auch private Repos mit Specs und arc42. Das ist in Ordnung, weil sie nur hinter dem Login erreichbar ist (Tailnet-Identität bzw. GitHub-Login). Der Eigentümer entscheidet mit der Seitenauswahl der Gastkonten (Spec 017), wer sie sieht.
- **Keine Inhalte außerhalb der Repos**: Statusdateien der Rollen (`activity.json`) enthalten nur kurze Texte, die die Rolle selbst für die Anzeige schreibt; Regel in der Vorlage: kein Inbox-Inhalt, keine Namen Dritter, höchstens 120 Zeichen.
- **Lese-Token** (zurückgestellt, kein Lese-Token; Entscheidung des Nutzers): Für den GitHub-Status legt der Nutzer ein neues fine-grained Token nur mit Leserechten an (Metadata, Pull requests, Actions, Deployments; nur die freigegebenen Repos) und trägt es im Broker als Geheimnis `github-lesen` mit Ziel `https://api.github.com` ein. Ohne Token läuft alles außer dem GitHub-Teil.
- **Härtung H1**: Mit getrennten Kennungen braucht der Generator Leserechte auf die Arbeitsverzeichnisse der Bau-Rollen (Gruppe, nur `x` auf das Rollenverzeichnis und `r` auf die Repos). Das wird bei der Umsetzung im Detail geprüft; ohne H1 ist alles dieselbe Kennung.
- **Kein Schreiben**: Die UI gibt nichts frei und merged nichts. Freigaben bleiben bei GitHub und im Broker (Step-up dort).
- **Seitenname**: `architektur`, Titel „Architektur“, Zone `public`; **standardmäßig an**, abschaltbar mit `POCKET_CONCIERGE_ARCHITEKTUR=0`. Begründung: Die Seite liest nur committete Repo-Inhalte, läuft ohne Netz und ohne Token und liegt hinter derselben Anmeldung wie `/concierge/`, das mehr zeigt. Konten mit „alle Seiten“ (Spec 017) sehen sie mit; wer das nicht will, gibt Gästen eine Auswahl ohne `architektur` oder setzt die Zone mit `sudo pocket-site zone architektur owner-only` (bleibt bei `pocket-update` erhalten, siehe plan.md).
- **arc42 dieses Repos** wird erst nach Freigabe des Nutzers fortgeschrieben (ADR-Skizze im Plan).

## Offene Fragen an den Nutzer (beantwortet)

Alle beantwortet am 2026-11-30 (siehe Clarifications): 1 zurückgestellt (kein Lese-Token), 2 nein (keine SVGs, nur PlantUML im Markdown), 3 ja (8–10 Abläufe), 4 ja (Java und Graphviz auf dem Server).

1. **Lese-Token für GitHub**: Einverstanden, ein zusätzliches fine-grained Token nur mit Leserechten anzulegen und im Broker als `github-lesen` einzutragen? (Standard: ja; ohne Token kein GitHub-Teil im Status.)
2. **SVGs einchecken**: Gerenderte SVGs neben den `.puml` committen, damit GitHub die Diagramme zeigt (Standard), oder nur beim Bau rendern (Repo schlanker, auf GitHub nur Quelltext)?
3. **Sequenzdiagramme zusammenfassen**: Die 24 Mermaid-Sequenzen in Kapitel 6 beim Umstellen auf etwa 8–10 Abläufe verdichten, die das Warum zeigen (Standard), oder 1:1 übertragen?
4. **Java und Graphviz auf dem Server**: Etwa 250 MB Platte und kurz rund 300 MB Speicher je Bau sind in Ordnung? (Standard: ja; Alternative: nur in der CI rendern, auf dem Server nur eingecheckte SVGs nutzen.)

## Betroffene arc42-Kapitel (nach Freigabe)

4 (Lösungsstrategie: Architektur-UI, Diagramm-Regel), 5 (Bausteine: Generator, Sammler, `pocket-activity`, Broker `/v1/pending`), 6 (Abläufe: Bau, Status), 7 (Verteilung: Dienst und Timer, Pakete), 8 (Konzepte: Doku und Diagramme, Datenschutz der UI), 9 (Arbeitsnummern ADR 53, 54; endgültig ADR 55, 56, 57), 10, 11 (Risiken), 12, 13, 14 (Glossar: C4, PlantUML). Alle Kapitel mit Diagrammen durch die Migration.

## Nachtrag 2026-11-30: Unterordner in arc42, kaputte Links, Testfix

**Input**: Auftrag des Concierge vom 2026-11-30. (a) Der Generator zeigt auch Unterordner von `docs/arc42/` (z. B. `docs/arc42/adr/` mit Einzel-ADRs). (b) Er prüft beim Bau alle relativen Links der angezeigten Markdown-Dateien gegen den Repo-Stand und zeigt je Repo eine Liste „Kaputte Links“; dazu ein CLI für die Bau-Rolle. (c) `host/tests/test-pocket-card.sh` isoliert seine Umgebung von echten Sockets des Servers.

### Anforderungen

- **FR-070**: Markdown-Dateien in Unterordnern von `docs/arc42/` bis zu zwei Ebenen tief (`docs/arc42/adr/x.md`, `docs/arc42/adr/alt/x.md`) erscheinen als eigene Seiten unter `r/<repo>/arc42/<ordner>/<datei>.html`. Tiefere Ebenen werden übersprungen. Es gelten dieselben Schutzregeln wie für Kapitel: nur committeter Stand an `HEAD`, keine Symlinks, höchstens 1 MB je Datei, dazu höchstens 500 arc42-Dateien je Repo.
- **FR-071**: In der Seitenleiste steht je Repo unter „Architektur“ nach den Kapiteln je Unterordner eine aufklappbare Gruppe (`adr/`, `adr/alt/`), Gruppen und Seiten nach Namen sortiert; die Gruppe der aktuellen Seite ist offen. Die arc42-Übersicht listet die Ordner, Blättern geht innerhalb eines Ordners.
- **FR-072**: Relative Links zwischen Kapiteln und Seiten in Unterordnern (auch auf einen Ordner, z. B. `adr/`) werden auf die erzeugten Seiten umgeschrieben. Ein Link auf einen Ordner zeigt auf dessen `README.md`, sonst auf die erste Seite.
- **FR-073**: Beim Bau prüft der Generator jeden relativen Link und jedes relative Bild in den angezeigten Markdown-Dateien (arc42 und Specs) gegen den committeten Stand: Kaputt ist ein Ziel, das es dort weder als Datei noch als Ordner gibt oder das aus dem Repo herauszeigt. Externe Links (`http`, `https`, `mailto`) werden nicht abgerufen, Anker innerhalb von Seiten nicht geprüft.
- **FR-074**: Je Repo gibt es die Seite `r/<repo>/links.html` mit Datei, Zeile und Ziel jedes kaputten Links. Menü, Übersicht des Repos, Startseite und die betroffene Seite zeigen die Anzahl als Plakette. Das Log des Baus nennt die Anzahl je Repo und gesamt, `pocket-architektur status` die Gesamtzahl.
- **FR-075**: `pocket-architektur links <pfad>` gibt die kaputten Links eines beliebigen Git-Checkouts (Stand an `HEAD`) als `Datei:Zeile → Ziel` aus, ohne zu schreiben; Exit 0 ohne, 1 mit kaputten Links, 2 bei Fehlern. `pocket-architektur check` nennt die Anzahl je Repo.
- **FR-076**: `host/tests/test-pocket-card.sh` setzt `PKK_ROLE_SOCKET` auf einen Pfad im Testverzeichnis, damit der Test auf dem Server nicht den echten Socket des Kartenverteilers erwischt. pocket-card nutzt keine weiteren Sockets (Eingang, Broker).

### Annahmen

- Die Zeile eines Links ist die erste Zeile seines Absatzes bzw. seiner Tabellenzeile, in der das Ziel steht; bei Referenz-Links die erste Zeile des Absatzes.
- Ein Link auf eine vorhandene Datei, die die Seite nicht anzeigt (z. B. Code), ist nicht kaputt; er führt wie bisher zu GitHub oder wird Text.
- Das ältere Layout `arc42/` im Wurzelverzeichnis wird nicht unterstützt (nicht mehr nötig).
- Erste Ebene eines Unterordners ohne `README.md` bekommt keine eigene Indexseite; die arc42-Übersicht listet ihn.
