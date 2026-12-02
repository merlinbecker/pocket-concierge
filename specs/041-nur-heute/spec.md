# Feature Specification: Nur noch die Tageskarte (Abschluss als Phase „abend“)

> **Status:** umgesetzt · Stand 2026-12-01  
> Gilt: Es gibt nur die Karte `heute` für alle Geräte; der Abschluss ist Phase `abend` mit `done`/`postponed`, `day-summary` wird nur noch als Altlast angenommen (ADR 77).

**Feature Branch**: `041-nur-heute`

**Created**: 2026-12-01

**Status**: Umgesetzt (2026-12-01)

**Input**: Entscheidung des Nutzers vom 01.12. (über den Concierge): Es gibt nur noch eine Kartenart, `heute`. Die Abendkarte (Layout `day-summary`, Typ `abend`, Schlüssel `abend-T`) entfällt. In der Phase `abend` zeigt die Tageskarte statt der offenen To-dos die Abschnitte „erledigt“ und „verschoben“ (`day.done`, `day.postponed`); Termine und „Gerade dran“ bleiben. Abheften übernimmt der Concierge selbst im Tagebuch.

## Überblick

Bisher gab es zwei Übersichtskarten: morgens bis abends `heute-T` (Layout `day`), ab 19:00 die Abendkarte `abend-T` (Layout `day-summary`). Beide hatten eigene Schalter in der Matrix (Spec 040), eigene Regeln beim Bilderrahmen (Abschluss-Typ im Profil, Spec 030) und eigene Aufträge an den Concierge (Spec 039). Künftig gibt es nur `heute-T`. Der Abschluss ist keine eigene Karte mehr, sondern eine Ansicht derselben Karte: Phase `abend` plus die Felder `done`/`postponed`.

## Clarifications

### Vorgaben (nicht neu zu fragen)

- Eine Kartenart `heute`; Typ `abend`, Layout `day-summary` und Schlüssel `abend-T` entfallen.
- Abschluss-Ansicht auf allen Geräten (Web, R1, Playdate-Rückfall-`elements`, PicPak in `server/picpak.py` und Spiegel in `render.js`): Termine, ERLEDIGT, VERSCHOBEN, Gerade dran.
- Der Abschluss des Bilderrahmens um 19:00 ist `heute` in Phase `abend` (Adapter, `framepush`, Bild-Abruf, Profil `abschluss`).
- Matrix nur `heute`, einmalige Migration per Meta-Schlüssel.
- Spec 039: ab 19:00 Auftrag „Abschluss für heute-T“ statt „abend-T“, einmal je Tag.
- `day-summary` wird weiter angenommen (als `day` mit Phase `abend`) und erzeugt einen Hinweis.

### Annahmen dieser Spec

- **Wann die Abschluss-Ansicht gilt:** Phase `abend` **und** die Karte trägt `day.done` oder `day.postponed`. Begründung: Die Phase `abend` beginnt nach der Uhr schon um 17:00, der Concierge liefert den Abschluss erst ab 19:00. Ohne die Felder bliebe von 17 bis 19 Uhr nur „Nichts erledigt“ stehen und die offenen To-dos verschwänden. Mit dieser Regel zeigt die Karte bis zur Lieferung des Abschlusses die To-dos, danach Erledigtes und Verschobenes. Der Server übernimmt `done`/`postponed` nur, wenn der Agent sie schickt (auch leer), damit „nicht geliefert“ und „nichts erledigt“ unterscheidbar bleiben.
- **Platz:** Drei Listen passen nicht mit je drei Zeilen auf 400×240. Im Abschluss zeigt der Abschnitt TERMINE nur den nächsten Termin und entfällt ganz, wenn keiner mehr ansteht; ERLEDIGT und VERSCHOBEN zeigen je 3 Einträge, mit Termin je 2. Begründung: Ab 19:00 stehen selten noch Termine an; so bleibt die Zahl der Zeilen wie bei der Tageskarte (Playdate 400×240: 2 Köpfe + 6 Zeilen bzw. 3 Köpfe + 5 Zeilen). Nicht gezeigte Einträge zählen in „+n weitere“; die offenen To-dos zählen im Abschluss nicht mit.
- **Bilderrahmen:** In der Ansicht `abend` (Abschluss, letzte Profilzeit bzw. Abruf nach Spec 039) bekommt die Tageskarte die Phase `abend` immer, auch wenn der Agent eine andere gesetzt hat (bisher nur bei `phase_auto`). Begründung: Der Abschluss heißt jetzt „Phase abend“; eine morgens gesetzte Phase darf ihn nicht verhindern.
- **Alte Abendkarten im Bestand:** Sie bleiben bis zum nächsten Aufräumen (seit dem Nachtrag 02.12. zu Spec 040 sofort, ADR 79; vorher 7 Tage, ADR 76) in der Datenbank, werden aber nicht mehr zugestellt: Die Migration löscht die Matrix-Zeilen `abend` und den Typ aus der Liste, `abend` gilt als stillgelegt (`is_on` immer falsch, auch für interaktive Geräte, sonst würde er als Overlay zugestellt), und an allen Geräten nimmt der Verteiler noch zugestellte `abend`-Karten zurück (Entfernen-Meldung wie bei Rechte-Minderung). Begründung: Löschen wäre unumkehrbar und unnötig, die Frist räumt sie ohnehin ab; Zurücknehmen verhindert, dass ein Gerät eine alte Abendkarte als Übersicht zeigt.
- **Altlieferungen:** Liefert eine Rolle noch `--typ abend` oder `day-summary` (alte Vorlage), wird daraus `heute` mit Schlüssel `heute-T` (statt `abend-T`) und Phase `abend`. Begründung: Genau das ist der neue Abschluss; so funktioniert ein Concierge mit alter `CLAUDE.md` weiter, ohne Abendkarten neu anzulegen.
- **`PKK_AUFFRISCHEN`:** Neuer Standard `heute=heute-{T},abschluss=heute-{T}@19:00`. Die Regel `abschluss` fordert ab der Startzeit (beim Rahmen: letzte Profilzeit, wenn das Profil einen Abschluss hat) einmal je Rahmentag „Abschluss für heute-T“ an, wenn die aktuelle `heute-T` noch kein `done`/`postponed` trägt (Vermerk `heute-T#abschluss` in `anforderungen`). Ein gesetzter alter Wert `abend=abend-{T}@…` wird als `abschluss=heute-{T}@…` gelesen.
- **Profil `abschluss`:** Wert `heute` (bisher `abend`). Er sagt nur noch „zur letzten Zeit Abschluss zeigen und anfordern“; die Migration setzt vorhandene Profile von `abend` auf `heute`. Die Rahmen-Ansicht zur letzten Zeit bleibt wie in Spec 030.
- **Abheften:** nichts zu bauen; die Aktion „Abheften“ entfällt aus Beispielen und Fixtures.

## User Scenarios & Testing *(mandatory)*

### User Story 1 – Abschluss auf allen Geräten (P1)

Der Concierge liefert um 19:00 `heute-T` mit `done`, `postponed`, dem nächsten Termin und `now`. Web, R1 und Bilderrahmen zeigen TERMINE (1), ERLEDIGT, VERSCHOBEN, GERADE DRAN; der Playdate zeigt die Rückfall-Elemente in derselben Reihenfolge.

**Abnahme:** (1) Phase `abend` mit `done` → keine To-dos, Abschnitte ERLEDIGT/VERSCHOBEN. (2) Phase `abend` ohne `done`/`postponed` → Tageskarte wie bisher. (3) Phase `mittag` mit `done` → Tageskarte wie bisher. (4) PicPak-PNG und Spiegel in `render.js` gleichen sich pixelgenau (Fixtures).

### User Story 2 – Eine Kartenart im Verteiler (P1)

**Abnahme:** (1) Matrix kennt nur `heute`; `set_matrix abend` → 400. (2) Migration einmalig: Matrix-Zeilen `abend` weg, Profile `abschluss: heute`, alte Abendkarten zurückgenommen, bleiben aber in der Datenbank. (3) `pocket-card --typ abend` bzw. `day-summary` landet als `heute-T`. (4) Ab 19:00 genau ein Auftrag „Abschluss für heute-T“ je Tag, keiner, wenn `heute-T` schon `done` trägt.

### User Story 3 – Rückwärtskompatible DSL (P2)

**Abnahme:** `day-summary` wird angenommen, als `day` mit Phase `abend` gespeichert und erzeugt den Hinweis „layout day-summary veraltet …“. DSL 1.9 erlaubt `done`/`postponed` in `day`.

## Requirements

- **FR-001** `cards.validate_card`: `LAYOUTS` nur `day`; `day-summary` → `day`, Phase `abend` fest, Hinweis; `done`/`postponed` in `day` erlaubt (je 7, Rest in `more`); Rückfall-`elements` im Abschluss: Kopf, Termin, Erledigt, Verschoben, „+n weitere“, „Gerade dran“.
- **FR-002** `cards.is_closing(day)`; `phase_at(..., force=True)` setzt die Phase auch ohne `phase_auto`.
- **FR-003** Renderer `render.js` (Profile 400×240, R1, PicPak-Spiegel) und `server/picpak.py`: Abschluss-Ansicht nach FR-001, Zeilenregel aus den Annahmen; `day-summary` wird wie `day`+`abend` gezeichnet.
- **FR-004** Kartenverteiler: `MATRIX_TYPES = ("heute",)`, stillgelegter Typ `abend`, Migration (Meta `nur_heute`), Ableitung und Altlieferungen nach `heute`, `PICPAK_PROFILE["abschluss"] = "heute"`, Rahmen-Auswahl ohne Abendkarte, Regel `abschluss` in `_requests`.
- **FR-005** `server/framepush.py`: nur `heute-T`, im Abschluss Phase `abend` erzwungen.
- **FR-006** Doku: DSL 1.9, Vorlage des Concierge, Anleitungen, arc42 (5, 6, 8, 9 mit ADR 77, 14), `CLAUDE.md`, Devlog.

## Betroffene arc42-Kapitel

5 (Bausteine Kartenverteiler, Renderer), 6 (Laufzeit Abschluss), 8 (Karten-DSL, Tageskarte), 9 (ADR 77; ADR 68 und 74 teilweise abgelöst), 14 (Glossar „Abendkarte“).

## Success Criteria

- Alle Tests in `server/tests`, `karten/tests`, `eingang/tests`, `host/tests` und die JS-Tests grün.
- Nach dem Einspielen kommt keine Karte vom Typ `abend` mehr an ein Gerät.
