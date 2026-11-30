# Research: Architektur-UI und Diagramme mit PlantUML C4

**Spec**: [spec.md](spec.md) | **Datum**: 2026-11-30

## 1. UI: drei Wege im Vergleich

| Kriterium | A: eigener statischer Generator (Python, markdown-it-py) | B: fertiges Docs-Werkzeug (MkDocs Material, Docusaurus) | C: dynamisch in pocket-server |
| --- | --- | --- | --- |
| Neue Abhängigkeiten | `markdown-it-py` (Debian/Ubuntu-Paket `python3-markdown-it`, MIT, auf dem Host schon vorhanden); eigenes CSS/JS ohne Bibliothek | MkDocs: `mkdocs`, `mkdocs-material`, `pymdown-extensions`, ein PlantUML-Plugin, rund 25 Pakete per pip in einem venv. Docusaurus: Node, React, mehrere hundert npm-Pakete | keine neuen Pakete, aber Markdown-Parser und Git-Zugriff in pocket-server |
| Mehrere Repos, automatisch | frei gestaltbar: eine Seite, viele Repos | ein Projekt je `mkdocs.yml`; mehrere Repos nur mit Monorepo-Plugin oder Kopierschritt und generierter Konfiguration | frei gestaltbar |
| Spec-Stand (Phase, Fragen) | eigene Logik, direkt im Generator | eigenes Plugin bzw. Vorverarbeitung nötig | eigene Logik |
| Status (laufend, Freigaben) | eigener kleiner Sammler schreibt `status.json`, Seite lädt per `fetch` | ebenso, aber ins Theme einzubauen (Overrides) | live je Anfrage |
| Suche, Seitenleiste, Plaketten | selbst gebaut, schlicht (Index als JSON, ~150 Zeilen JS) | sehr gut, fertig (Material: lunr lokal) | selbst gebaut |
| Lokal, kein CDN | ja, vollständig unter Kontrolle | Material lädt standardmäßig Google Fonts; abschaltbar (`font: false`), Plugins prüfen. Docusaurus: ok, aber Build schwer | ja |
| Sicherheit | rohes HTML aus, Links prüfen, läuft als eigener Dienst ohne Netz | Material erlaubt rohes HTML in Markdown (abzuschalten nur per Erweiterung); Plugins führen Code aus | pocket-server ist die Anmeldestelle der Frontdoor (`/auth/check`); mehr Code dort heißt mehr Angriffsfläche an der empfindlichsten Stelle |
| Betrieb | Timer, Neubau nur bei neuem `HEAD`; Ausgabe über `pocket-site --static` (vorhanden) | venv pflegen, Updates; Zukunft unsicher (MkDocs 1.x kaum noch gepflegt, das Material-Team setzt auf einen Nachfolger) | Last bei jedem Aufruf, Neustart von pocket-server bei Änderungen |
| Aufwand | mittel (Generator, Vorlagen, CSS) | mittel (Integration statt Bau), dafür fremde Struktur | mittel, plus Risiko |

**Entscheidung: A, eigener statischer Generator** (ADR-Skizze 53 in [plan.md](plan.md)).

Begründung: Die besonderen Teile (Repos automatisch, Spec-Phasen, Status, Diagramm-Prüfung) müssten bei B ohnehin selbst gebaut werden; was B fertig liefert (Suche, Navigation, Theme), ist für eine Handvoll Repos mit wenig Code machbar. A kommt mit einem einzigen Distributionspaket aus, passt zum Stil der Web-UI (`server/web/` ohne Build, ohne Bibliotheken) und hält pocket-server klein. C wurde verworfen, weil die Anmeldestelle der Frontdoor nicht zum Dokumenten-Renderer werden soll und Live-Rendering keinen Vorteil bringt: Repos ändern sich nur mit Commits.

Verworfen außerdem: GitHub Pages bzw. ein öffentlicher Dienst (private Repos, Login), Mermaid-JS bzw. PlantUML im Browser (Abhängigkeit im Browser, CSP, Regel des Nutzers).

## 2. Markdown-Rendering

- `markdown-it-py` 3.x (MIT), Preset `commonmark` plus `table` und `strikethrough`, `html=False`, `linkify=False`. Aufgabenlisten (`- [x]`) und Überschriften-Anker als kleine eigene Regeln, ohne `mdit-py-plugins`.
- `validateLink` des Parsers erlaubt kein `javascript:`/`data:` (außer Bildern); der Generator erlaubt zusätzlich nur `http`, `https`, `mailto` und relative Ziele.
- Relative Links werden umgeschrieben: Kapitel und Specs auf Seiten der UI, andere Repo-Dateien auf `https://github.com/<owner>/<repo>/blob/<commit>/<pfad>`, falls `origin` auf GitHub zeigt, sonst Text.
- CI: `pip install markdown-it-py==3.*`; auf dem Host `python3-markdown-it` aus apt (Ubuntu 24.04: 3.0.0).

## 3. PlantUML lokal rendern

### Varianten

| Weg | Bewertung |
| --- | --- |
| `plantuml.jar` per `java -jar` im Bau (CI und Server) | **gewählt.** Ein JVM-Aufruf für alle Dateien (`-tsvg -failfast2`), wenige Sekunden. Keine dauerhafte Last. |
| Lokaler PlantUML-Server (`-picoweb` oder Jetty-WAR) als Dienst | verworfen: dauerhaft ~300 MB Speicher und ein weiterer Port für etwas, das nur bei Commits gebraucht wird. |
| Kroki selbst gehostet | verworfen: Container und mehrere Dienste. |
| Öffentlicher Server `plantuml.com` | ausgeschlossen (Regel des Nutzers, Datenschutz: private Repos). |
| Smetana (in PlantUML eingebaute Java-Portierung von dot) statt Graphviz | Rückfall: erspart Graphviz, Layout aber weniger ausgereift. Gewählt bleibt Graphviz; `!pragma layout smetana` ist erlaubt, falls ein Diagramm damit besser aussieht. |

### Abhängigkeiten und Lizenzen

| Teil | Quelle | Lizenz | Hinweis |
| --- | --- | --- | --- |
| PlantUML | Maven Central `net.sourceforge.plantuml:plantuml-mit`, Version festgelegt (Stand der Recherche: `1.2026.10`), SHA-256 im Repo | **MIT** (PlantUML gibt es als GPL, LGPL, Apache, EPL und MIT; die MIT-Variante lässt nur ditaa und LaTeX-Formeln weg, die hier nicht gebraucht werden) | Wird nur ausgeführt, nicht mit Code verbunden oder weitergegeben; die MIT-Variante vermeidet trotzdem jede Copyleft-Frage. |
| Java-Laufzeit | Ubuntu `default-jre-headless` (OpenJDK) bzw. `actions/setup-java` (Temurin) | GPLv2 mit Classpath Exception | Nur Laufzeit. Etwa 200 MB Platte. |
| Graphviz | Ubuntu `graphviz` | EPL-1.0 | Nur als Programm `dot` aufgerufen. |
| C4-PlantUML | GitHub `plantuml-stdlib/C4-PlantUML`, Version festgelegt (Stand: `v2.14.0`) | **MIT** (geprüft über die GitHub-API) | Lokale Kopie der benötigten `.puml` samt `LICENSE` unter `tools/plantuml/c4/`; Lizenzhinweis bleibt erhalten. |
| markdown-it-py | apt bzw. pip | MIT | |

Die gerenderten SVGs enthalten nur unsere Inhalte; keine Lizenzpflichten aus den Werkzeugen.

Alternative zur Kopie: PlantUML bringt C4-PlantUML in seiner Standardbibliothek mit (`!include <C4/C4_Container>`), also auch offline. Verworfen als Hauptweg, weil die C4-Version dann an der PlantUML-Version hängt und die Lizenzdatei nicht im Repo liegt; die Kopie macht die Version sichtbar und erfüllt den Wunsch nach einer lokalen Kopie ausdrücklich.

### Sicherheit beim Rendern

PlantUML kann Dateien und URLs einbinden. Aufruf mit `-DPLANTUML_SECURITY_PROFILE=ALLOWLIST` und `-Dplantuml.allowlist.path=<repo>/docs:<repo>/tools/plantuml`; kein `!includeurl`. Das Prüfskript lehnt zusätzlich `!include http…` und `!includeurl` vor dem Rendern ab. Umgesetzt: Includes nur über Namen der lokalen Kopie (`!include C4_Container.puml`, `!include stil.puml`), aufgelöst über `-Dplantuml.include.path`; die C4-Dateien binden sich untereinander relativ ein (`-DRELATIVE_INCLUDE=.`), ihre URL-Zweige werden nie ausgewertet. Allowlist nur `tools/plantuml/`. Auf dem Server läuft der Bau ohne Netz (`PrivateNetwork=yes`).

### Aktualität eingecheckter SVGs

*Entfällt nach Entscheidung 1 des Nutzers (2026-11-30): Es werden keine SVGs eingecheckt; Diagramme stehen nur als ```` ```plantuml ````-Block im Markdown und werden in der CI bzw. beim Bau gerendert. Der folgende Absatz bleibt als Begründung für den verworfenen Weg.*

Graphviz-Versionen in CI und Server unterscheiden sich, also kein Byte-Vergleich der SVGs. Das Render-Skript schreibt stattdessen einen Kommentar `<!-- puml-sha256: <hash> -->` ins SVG; Hash über Quelle, `stil.puml` und C4-Version. Die CI rechnet nach (deterministisch) und rendert zusätzlich alles, um Syntaxfehler zu finden.

### Seitengröße DIN A4 hochkant

Nutzfläche 170 × 257 mm (20 mm Rand). Damit Schrift (PlantUML-Standard 12–14 px) gedruckt nicht unter 8 pt fällt, darf ein Diagramm höchstens um den Faktor 0,8 verkleinert werden: **viewBox höchstens 800 × 1200 px**. Querformat (Breite > Höhe) gibt eine Warnung, keinen Fehler. Der gemeinsame Stil (`tools/plantuml/stil.puml`) setzt `LAYOUT_TOP_DOWN()`, lesbare Schriftgrößen, gedeckte Farben, `HIDE_STEREOTYPE()` und eine Legende nur bei Bedarf. Leitlinie: höchstens etwa 12 Elemente je Diagramm, eher zwei Diagramme als eines, das schrumpft.

### Diagrammtypen

| Mermaid heute | PlantUML künftig |
| --- | --- |
| `C4Context`, `C4Container` | `C4_Context.puml`, `C4_Container.puml` |
| `flowchart` (Bausteine, Verteilung) | `C4_Component.puml`, `C4_Deployment.puml`, je nach Inhalt |
| `sequenceDiagram` (24, Kapitel 6) | `C4_Sequence.puml` bzw. `C4_Dynamic.puml`; verdichtet auf die Abläufe, die eine Entscheidung erklären |
| `stateDiagram-v2` | PlantUML-Zustandsdiagramm mit `stil.puml` |

## 4. Repos finden

| Weg | Bewertung |
| --- | --- |
| `projekte.md` der Bau-Rolle lesen | verworfen: private Datei, freies Format, liegt nicht im öffentlichen Repo. |
| Nur Konfigurationsdatei mit Pfaden | verworfen als einziger Weg: neue Repos kämen nicht automatisch. |
| **Verzeichnis-Scan** der Rollen vom Typ `bauen` (`POCKET_CONCIERGE_ROLE_TYPES`, vorhanden seit den Rollentypen), eine Ebene tief nach `.git`, **plus optionale** `architektur.conf` | **gewählt.** Automatisch, generisch, Ausnahmen konfigurierbar. |

## 5. Datenquellen für „laufend“ und „Freigaben“

| Anzeige | Quelle | Weg |
| --- | --- | --- |
| Offene PRs, Checks, Merge bereit | GitHub REST: `GET /repos/{o}/{r}/pulls?state=open`, `GET /repos/{o}/{r}/commits/{sha}/check-runs` | Sammler (systemd-Dienst `pocket-architektur`, Identität `dienst:pocket-architektur`) über `pocket-secret http` mit Geheimnis `github-lesen`; der Broker setzt das Token ein, der Sammler sieht es nie. |
| Laufende Workflows und Deploys | `GET /repos/{o}/{r}/actions/runs?status=in_progress` | wie oben |
| Deploy-Approve | `GET /repos/{o}/{r}/actions/runs?status=waiting`, dann `GET …/runs/{id}/pending_deployments` | wie oben; Link auf den Lauf, freigeben nur auf GitHub |
| Broker-Anfragen, privilegierte Aktionen (auch `pocket-update` außerhalb der Positivliste) | Broker | neue Route `GET /v1/pending` der Rollen-Schnittstelle, nur für `dienst:pocket-architektur`, ohne Zweck und Parameter |
| Unteragenten der Bau-Rolle | Aktivitätsdatei je Rolle | `pocket-activity` (neu) schreibt `<rolle>/.pocket/activity.json`; Hooks der Bau-Rolle rufen es auf |
| `pocket-update` läuft | lokale Sperrdatei | Sammler liest sie |

Verworfen:

- **`gh` mit dem PAT der Bau-Rolle**: läge als Datei im Home, hat Schreibrechte und umginge den Broker (Verfassung VI).
- **Browser fragt GitHub selbst**: bräuchte ein Token im Browser.
- **Browser fragt `/broker/api/state`**: nur für den Eigentümer mit Broker-Sitzung, koppelt an die interne Web-API des Brokers und zeigt mehr als nötig.
- **GitHub App statt fine-grained Token**: sauberer bei vielen Repos, aber mehr Einrichtung; später möglich, der Sammler ändert sich dabei nicht.

Abfragelast: je Repo höchstens alle 5 Minuten 3–4 Anfragen mit `If-None-Match` (304 zählt bei GitHub nicht gegen das Limit). Bei 4 Repos weit unter 5000 Anfragen je Stunde.

Rechte des Lese-Tokens (fine-grained, nur ausgewählte Repos): Metadata read, Pull requests read, Actions read, Deployments read, Commit statuses read. Kein Schreibrecht.

## 6. Unteragenten erkennen

Claude Code kennt Hooks für Unteragenten (Start und Ende). Die Vorlage der Bau-Rolle registriert sie in den Projekteinstellungen der Rolle und ruft `pocket-activity start|done` mit Kennung und kurzem Text auf; fehlen die Hooks in der installierten Version, steht in der Arbeitsanweisung der Aufruf von Hand. Lebenszeichen (`beat`) setzt die Rolle bei Phasenwechseln; Einträge ohne Lebenszeichen seit 2 Stunden gelten als veraltet, nach 24 Stunden fallen sie weg.

## 7. Bau auslösen

Timer jede Minute: `git rev-parse HEAD` je Repo (billig), Neubau nur des geänderten Repos plus Menü und Suchindex. Kein inotify auf Rollenverzeichnisse (viele Dateien, Inbox), kein Git-Hook im Repo (müsste in jedem Repo eingerichtet werden).
