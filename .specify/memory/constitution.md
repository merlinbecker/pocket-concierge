<!--
Sync Impact Report (1.1.0 → 1.2.0, 2026-11-30, Spec 019)
- Neu: Prinzip VIII „Spec Kit, arc42 und Diagramme“ (Regel des Nutzers für alle Repos)
- Angeglichen: CLAUDE.md (Abschnitt „Diagramme“), host/templates/bauen/CLAUDE.md
- Vorlagen von Spec Kit: unverändert
-->
# Pocket Concierge Constitution

Grundsätze für alle Specs, Pläne und Umsetzungen in diesem Repo. Sie fassen die Regeln aus `CLAUDE.md` zusammen; bei Widerspruch gilt diese Verfassung und `CLAUDE.md` wird angeglichen.

## Kernprinzipien

### I. Generisch und öffentlich
Das Repo ist öffentlich. Keine persönlichen Daten, Namen, Hostnamen, IP-Adressen, Rollennamen einer Instanz, Tokens oder Inbox-Inhalte. Alles Instanzspezifische kommt über Umgebungsvariablen, `/etc/pocket-concierge/` oder GitHub-Secrets. Sensible Werte in Pulumi als Secret markieren.

### II. Dünner Client
Der Client (Playdate, Web-Simulator) bleibt so dumm wie möglich. Neue Darstellungen kommen über die Karten-DSL (`docs/karten-dsl.md`), nicht über Client-Updates. Alle Logik liegt auf dem Server.

### III. Robust und asynchron
Store-and-forward mit IDs und idempotenten, fortsetzbaren Uploads. Upload, Transkription und Agent sind über eine Queue entkoppelt. Agent-Ausgaben werden immer validiert; kaputtes JSON wird zur Textkarte, nie zum Absturz.

### IV. Host idempotent und anbieterunabhängig
`host/` richtet einen Server ohne Annahmen über den Anbieter ein. Jedes Skript darf beliebig oft laufen. Host-Änderungen kommen per `sudo pocket-update` auf den Server, nie durch Neubau über Pulumi. Bash-Skripte sind `shellcheck`-sauber.

### V. Testbar ohne echte Abhängigkeiten (nicht verhandelbar)
Jede Änderung ist lokal prüfbar: Attrappen per `PATH` für `claude`, `systemctl`, `tmux` u. Ä., `PDC_AGENT=echo` für den Server, `tools/fake_playdate.py` für den Client. Hardware-Verhalten (Netzwerk, Mikrofon) gilt erst nach einem Test auf echtem Gerät als bestätigt.

### VI. Sparsam und sicher im Betrieb
Alle Rollen teilen sich eine Quota: Abläufe respektieren die Quota-Pause und wecken nicht unnötig. Externe Tools nur über den Rechte- und Tool-Broker. Spracherkennung als austauschbarer Provider; Audio geht nur an Drittanbieter, wenn die Instanz das ausdrücklich konfiguriert.

### VII. Architektur immer aktuell (nicht verhandelbar)
`docs/arc42/` ist die verbindliche Beschreibung der Architektur, ein Dokument pro Kapitel. Jede Spec nennt die betroffenen Kapitel. Jeder Plan prüft sie gegen arc42, und jede Umsetzung aktualisiert sie im selben Commit: Bausteine (5), Laufzeitsicht (6), Verteilung (7), Konzepte (8), ADR (9), Risiken (11), Meilensteine (12) und Offene Fragen (13). Ein Feature gilt erst als fertig, wenn arc42 zum Code passt.

### VIII. Spec Kit, arc42 und Diagramme (gilt für alle Repos der Bau-Rolle)
Jedes Repo arbeitet mit Spec Kit und beschreibt seine Architektur als arc42 unter `docs/arc42/`, ein Kapitel je Markdown-Datei. Alle Grafiken entstehen als PlantUML mit C4-PlantUML aus einer lokalen Kopie, direkt als ```` ```plantuml ````-Block im Markdown; Bilder oder eigene Diagrammdateien werden nicht eingecheckt. Strukturen als C4 (Kontext, Container, Komponente, Verteilung), Abläufe als Sequenz. Jedes Diagramm passt auf DIN A4 hochkant (höchstens 800 × 1200 px), ist eher vertikal, hat wenige Elemente und zeigt das Warum statt Implementierungsdetails, die in den Text gehören. Gerendert wird nur lokal, in der CI und beim Bau der Architektur-Seite, nie über einen fremden Online-Renderer. Mermaid ist nicht erlaubt; die CI prüft Renderbarkeit, Format und dass kein Mermaid vorkommt.

## Sprache und Doku

Doku, Kommentare, Specs und Commit-Messages auf Deutsch, Bezeichner im Code auf Englisch. Jede Funktion, die den Betrieb ändert, aktualisiert die betroffene Doku (`docs/rollen.md`, `docs/bootstrap.md`) und das Devlog des Tages.

## Arbeitsablauf

1. Vorhaben stehen in `docs/backlog/`. Daraus entsteht mit Spec Kit: `/speckit-specify` → `/speckit-plan` → `/speckit-tasks` → `/speckit-implement`. Kein Code ohne Spec und Plan.
2. Die Bau-Rolle geht alle Phasen selbstständig durch. Sie hält nur bei echten Blockern an (fehlende Rechte, Entscheidungen, die nur der Nutzer treffen kann, Unumkehrbares) und hält Annahmen in der Spec fest.
3. Kleine Schritte: ändern, Tests und Linter, committen, pushen.
4. arc42 im selben Commit nachziehen (Prinzip VII).
5. Nach dem Push melden, ob ein `sudo pocket-update` nötig ist; die Bau-Rolle darf es selbst einspielen.

## Governance

Diese Verfassung steht über einzelnen Specs und Plänen. Änderungen per Commit mit kurzer Begründung; Version nach SemVer (MAJOR: Prinzip entfällt oder ändert sich grundlegend, MINOR: neues Prinzip, PATCH: Klarstellung).

**Version**: 1.2.0 | **Ratified**: 2026-11-28 | **Last Amended**: 2026-11-30
