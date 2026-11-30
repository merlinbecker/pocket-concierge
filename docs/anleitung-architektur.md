# Anleitung: Architektur-Seite `/architektur/`

Stand: gebaut, **standardmäßig an** (`POCKET_CONCIERGE_ARCHITEKTUR=1`). Spec: [019](../specs/019-architektur-ui/spec.md). Platzhalter: `<server>` ist die Adresse deiner Web-UI, `<benutzer>` der Pocket-Benutzer.

## Was die Seite zeigt

- **Seitenleiste**: je Repo der Bau-Rolle ein Eintrag mit Übersicht, Specs und den arc42-Kapiteln. Neue Repos erscheinen automatisch, sobald die Bau-Rolle sie in ihr Arbeitsverzeichnis klont (innerhalb von etwa einer Minute).
- **Specs**: offene Specs oben mit Phase (`specify`, `plan`, `tasks`, `implement k/n`), offenen Fragen und Annahmen; abgeschlossene kompakt mit was, warum, wann. Jede Spec ist mit Plan, Recherche, Aufgaben usw. lesbar.
- **Architektur**: jedes arc42-Kapitel (`docs/arc42/NN-….md`) als eigene Seite mit Inhaltsverzeichnis und vor/zurück. Diagramme (```` ```plantuml ````-Blöcke) werden auf dem Server gerendert. Unterordner bis zwei Ebenen tief (z. B. `docs/arc42/adr/` mit Einzel-ADRs) erscheinen im Menü als aufklappbare Gruppe, nach Dateinamen sortiert; ein Link auf den Ordner führt zu dessen `README.md`. Relative Links zwischen Kapiteln und ADRs zeigen auf die erzeugten Seiten.
- **Kaputte Links**: Beim Bau prüft der Generator jeden relativen Link und jedes Bild in den angezeigten Dateien (arc42 und Specs) gegen den committeten Stand. Kaputte stehen je Repo auf einer eigenen Seite (Datei, Zeile, Ziel), die Anzahl als rote Plakette im Menü, in der Übersicht und auf der Startseite. Externe Links werden nicht abgerufen.
- **Startseite**: Kästen „Laufend“ und „Freigaben nötig“. Heute nur aus lokalen Quellen: ein laufendes `pocket-update` bzw. Wartungsfenster und offene Anfragen oder privilegierte Aktionen im Rechte-Broker (nur Zahlen, mit Link auf `/broker/`). Der Status aus GitHub (PRs, Deploys) folgt mit dem Konzept „GitHub nur über den Broker“.
- **Suche** über alle Repos (Titel, Überschriften, Text), im Browser, ohne Serveranfrage.

Gezeigt wird immer der **committete Stand** (`HEAD`) des aktuellen Zweigs, nie die Arbeitskopie, und nur Markdown unter `docs/arc42/` und `specs/` sowie dort eingebundene Bilder. Code, `README.md`, Inbox, `stand.md` und `projekte.md` liest die Seite nie.

## Wer sie sieht

Wie jede Seite der Frontdoor nur nach Anmeldung (Tailnet-Identität bzw. GitHub-Login), Zone `public`. Auch **private Repos** erscheinen. Konten mit „alle Seiten“ (Spec 017) sehen die Seite mit. Wer das nicht will:

```sh
sudo pocket-site zone architektur owner-only   # nur du; bleibt bei pocket-update erhalten
```

oder Gastkonten auf `/broker/` eine Seitenauswahl ohne `architektur` geben.

## Einrichtung und Prüfung

Alles macht `sudo pocket-update` (Abschnitt 6a von `setup-host.sh`):

| Was | Wo |
| --- | --- |
| Pakete `default-jre-headless`, `graphviz`, `fonts-dejavu-core`, `fontconfig`, `python3-markdown-it` (ohne Recommends) | apt, etwa 250 MB |
| `plantuml.jar` in der MIT-Variante, Version und SHA-256 aus `tools/plantuml/plantuml.lock` | `/usr/local/lib/pocket-concierge/plantuml/`, etwa 18 MB |
| Ausgabe der Seite | `~<benutzer>/sites/architektur/` (einige MB) |
| Cache (Diagramme, Zustand) | `~<benutzer>/.cache/pocket-architektur/` |
| Timer `pocket-architektur.timer`, Dienst `pocket-architektur.service` | jede Minute; Neubau nur bei neuem Commit, ohne Netz, schreibt nur Ausgabe und Cache |
| Seite `/architektur/` (statisch, ohne SPA-Rückfall) | `/etc/pocket-concierge/sites.d/architektur.conf` |

Prüfen:

```sh
pocket-status                                  # Zeile „Architektur: /architektur/ zuletzt gebaut …“
systemctl list-timers pocket-architektur.timer
journalctl -u pocket-architektur -n 20         # „gebaut: n Repos, … Diagramme, … fehlerhaft, … kaputte Links“
pocket-architektur check                       # gefundene Repos, Specs, Kapitel, kaputte Links (als <benutzer>)
```

Kaputte Links eines Repos lokal ausgeben (beliebiger Checkout, Stand an `HEAD`, schreibt nichts):

```sh
pocket-architektur links ~/roles/<rolle>/<repo>   # Datei:Zeile → Ziel; Exit 1, wenn es kaputte gibt
```

Dann im Browser `https://<server>/architektur/` öffnen.

## Einstellungen

- Abschalten: `POCKET_CONCIERGE_ARCHITEKTUR=0` in `/etc/pocket-concierge/pocket-concierge.env`, dann `sudo pocket-update`. Timer und Seite verschwinden, die Pakete bleiben.
- Optional `/etc/pocket-concierge/architektur.conf` (wird nie von einer Shell eingelesen):

  ```text
  order   beispiel-app pocket-concierge     # Reihenfolge im Menü
  title   beispiel-app Beispiel-App         # Anzeigename
  exclude experiment                        # nicht anzeigen
  repo    extern /home/<benutzer>/extern/<repo>   # Repo außerhalb der Rollen
  ```

- Neu bauen erzwingen: `sudo -u <benutzer> pocket-architektur build --force` (mit den Variablen der Unit) oder einfach einen Commit abwarten.

## Diagramme schreiben (alle Repos)

Regel aus der Verfassung (Prinzip VIII): nur PlantUML mit C4-PlantUML als ```` ```plantuml ````-Block im Markdown, keine Bilddateien, kein Mermaid, DIN A4 hochkant (höchstens 800 × 1200 px), Fokus auf das Warum.

````markdown
```plantuml
@startuml
!include C4_Container.puml
!include stil.puml
Person(nutzer, "Nutzer")
System_Boundary(s, "Beispiel") {
  Container(web, "Web-UI", "HTML", "zeigt Karten")
}
Rel(nutzer, web, "nutzt")
@enduml
```
````

Lokal prüfen (mit Java, Graphviz und der Jar): `PLANTUML_JAR=/usr/local/lib/pocket-concierge/plantuml/plantuml.jar python3 tools/plantuml/pumldoc.py check`. Ohne Jar prüft das Werkzeug nur Mermaid, Rahmen und Includes. In der CI rendert der Workflow „Docs“ alles.

Plaketten auf der Seite: „Diagramm fehlerhaft“ (Syntaxfehler oder zu groß), „Diagramm nicht migriert“ (Mermaid), „Diagramm nicht gerendert“ (PlantUML fehlt auf dem Server).
