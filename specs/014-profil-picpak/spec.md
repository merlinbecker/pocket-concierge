# Feature Specification: Kartenprofil „picpak-400x300“ für einen E-Ink-Bilderrahmen

> **Status:** umgesetzt, teils ersetzt durch Spec 021 und 042 · Stand 2026-12-01  
> Das Profil `picpak-400x300` gilt. Layout und Farben kommen aus [Spec 021](../021-picpak-farbe/spec.md); das Bild entsteht künftig nur aus der Tilemap (Spec 042).

**Feature Branch**: `main` (kein eigener Branch, wie Spec 007 bis 013)

**Created**: 2026-11-30

**Status**: Umgesetzt (2026-11-30); Layout, Rand, Farben und Zeilenregel abgelöst durch [Spec 021](../021-picpak-farbe/spec.md) nach dem Test auf dem echten Rahmen; Upload: Spec 020

**Input**: Auftrag der koordinierenden Bau-Rolle: „Profil ‚picpak-400x300‘ für einen E-Ink-Bilderrahmen (400×300 px, kann Schwarz, Weiß, Rot und Gelb). Gleiche Tilemap, Schrift und Kartenlogik wie das Profil 400×240. Die zusätzlichen 60 px sinnvoll nutzen, Regel festlegen und dokumentieren. Reine Darstellung: keine Aktionen, keine Fußzeile ‚A Aktionen‘, kein Overlay, kein Fokus. Nur Schwarz und Weiß; Rot und Gelb höchstens als spätere Option. Eigener Adapter, eng am Playdate-Profil. Erste Karte ist ‚Heute‘ (Spec 013), die anderen Kartentypen ordentlich, aber einfach. Auf dem Server ein PNG 400×300, 1 Bit, exakt (0,0,0) und (255,255,255), ohne Antialiasing und Dithering. Pillow ist als Abhängigkeit freigegeben; Alternative render.js headless über node, Entscheidung in research.md. Web-Vorschau und Server-PNG mit demselben Layout, ideal mit Paritätstest. Schnittstelle: lokaler interner Endpunkt mit Card-Token oder CLI. Upload zum Bilderrahmen-Dienst nicht Teil dieser Spec (kommt über den Rechte-Broker, Spec 005). Vorschau in der Web-UI, wenn billig.“

## Überblick

Neben Web-UI und Playdate soll ein E-Ink-Bilderrahmen (Gerätetyp PicPak bzw. open-picpak, 400×300 Pixel) die Tageskarte zeigen. Der Rahmen bekommt fertige Bilder über einen externen Bilderrahmen-Dienst; er rendert nichts selbst und hat keine Tasten. Der Server zeichnet die Karte deshalb selbst als PNG im neuen **Kartenprofil `picpak-400x300`**: gleiche Tiles, gleiche Schrift, gleiche Kartenlogik wie das Profil 400×240, aber ohne Bedienung und mit 60 Pixel mehr Höhe für mehr Einträge. Die Web-UI zeigt dasselbe Bild als Vorschau.

## Clarifications

### Session 2026-11-30 (Vorgaben der koordinierenden Bau-Rolle, nicht neu zu fragen)

- Farben? → Nur Schwarz und Weiß. Rot und Gelb nur als spätere Option in arc42.
- Bedienung? → Keine: keine Aktionen, kein Overlay, kein Fokus, keine Fußzeile „A Aktionen“.
- Upload? → Nicht Teil dieser Spec. Er kommt über den Rechte-Broker (Spec 005): PNG 400×300 per PUT mit Bearer-Token an einen Upload-Endpunkt des Bilderrahmen-Dienstes. Hier nur als Schnittstelle bzw. offener Punkt.
- Neue Abhängigkeit? → Pillow ist freigegeben.
- Benennung im Repo: Der externe Dienst heißt nur „Bilderrahmen-Dienst“; der Gerätetyp PicPak bzw. open-picpak ist erlaubt.

### Annahmen dieser Spec (vom Plan zu bestätigen)

- **Profilname** `picpak-400x300`, Kurzform `picpak` (Abfrageparameter der Web-UI). Das bisherige Profil heißt im Code `playdate-400x240`; es bleibt Standard.
- **Rendern auf dem Server mit Pillow** als Python-Nachbau des Renderers für dieses Profil (Begründung in research.md: node ist auf dem Server nicht für den Dienst vorgesehen, render.js braucht ein Canvas). Der Web-Renderer bekommt dasselbe Profil für die Vorschau.
- **Parität** durch Referenzbilder: Beispielkarten mit fertigem PNG unter `server/tests/fixtures/picpak/`. Der Python-Test und der node-Test des Web-Renderers (mit einer pixelgenauen Canvas-Nachbildung) müssen jeweils exakt dieses Bild ergeben. Damit sind beide Renderer pixelgleich.
- **Regel für die zusätzlichen 60 px** (Tageskarte und Ergebniskarte): Die Listen bekommen zusammen **9 statt 6 Zeilen**. Jede Liste zeigt zuerst bis zu 3 Einträge; freie Zeilen gehen zuerst an die obere Liste (Termine bzw. Erledigt), dann an die untere (To-dos bzw. Verschoben), je Liste höchstens 6. Die untere Liste rückt direkt unter die obere. Eine leere Liste belegt eine Zeile für ihren Hinweis. Beispiele: 5 Termine und 6 To-dos → 5 + 4; 1 Termin und 8 To-dos → 1 + 6; 6 und 6 → 6 + 3.
- **Mehr Einträge vom Server**: Bisher behielt der Server je Liste 3 Einträge. Damit der Rahmen mehr zeigen kann, behält er künftig **bis zu 6** je Liste; `more` zählt nur noch, was darüber hinausgeht oder der Agent gar nicht schickt. Jedes Profil zählt selbst, was es nicht zeigt, und zeigt „+n weitere“ = `more` + nicht gezeigte Einträge. Das Profil 400×240 zeigt weiter je 3 an fester Stelle; die Rückfall-`elements` für den Playdate auch. Karten-DSL 1.4, abwärtskompatibel.
- **Fußzeile** der Tageskarte im Rahmen: Linie und links „+n weitere“, rechts nichts. Andere Karten haben im Rahmen keine Fußzeile; ihr Inhalt reicht bis zum unteren Rand.
- **Andere Karten** („ordentlich, aber einfach“): Kopf wie im Web (schwarz, Kind-Icon, fetter Titel), aber ohne Seitenzahl; Elemente wie im Web untereinander, ohne Scrollen (was nicht passt, wird abgeschnitten), `choices` erscheinen nicht, Checklisten ohne Fokus und ohne „vorgemerkt“.
- **Ohne Karte** zeigt das Profil mittig „Keine Karte“.
- **Schnittstelle**: (1) CLI `python3 server/picpak.py --card <datei.json|-> -o out.png` (prüft die Karte wie der Server); (2) lokaler Endpunkt `GET /internal/render/picpak?key=<Schlüssel>` mit `X-Card-Token` wie `/internal/cards`, nur von 127.0.0.1 ohne Weiterleitungs-Kopfzeilen; ohne `key` die Tageskarte von heute (`heute-<Datum>`). Er liefert die neueste Karte mit diesem Schlüssel als `image/png`.
- **Vorschau** in der Web-UI über `/concierge/?profile=picpak`: Canvas 400×300 im selben Profil, ohne Aktionen; Blättern bleibt.
- **Agent**: Die Vorlage der Concierge-Rolle darf bis zu 6 Einträge je Liste empfehlen. Bestehende `CLAUDE.md` von Rollen werden nicht angepasst; bis dahin schickt der Concierge weiter 3, und der Rahmen zeigt 3 + 3.

## User Scenarios & Testing *(mandatory)*

### User Story 1 – Tageskarte als PNG für den Bilderrahmen (Priority: P1)

Der Rechte-Broker (später) oder der Nutzer holt die Tageskarte als PNG 400×300, 1 Bit, und schickt sie an den Bilderrahmen-Dienst.

**Why this priority**: Kern des Auftrags; ohne Bild gibt es nichts für den Rahmen.

**Independent Test**: `python3 server/picpak.py --card beispiel.json -o heute.png` bzw. `curl -H "X-Card-Token: …" http://127.0.0.1:8000/internal/render/picpak?key=heute-2026-12-02 -o heute.png`; Bild ansehen.

**Acceptance Scenarios**:

1. **Given** eine Tageskarte `day`, **When** sie im Profil `picpak-400x300` gerendert wird, **Then** ist das Ergebnis ein PNG mit 400×300 Pixeln, 1 Bit, nur (0,0,0) und (255,255,255).
2. **Given** dieselbe Karte, **Then** zeigt das Bild Kopf, Schraffur, Termine und To-dos wie im Web, aber keine „A Aktionen“, keinen Fokusrahmen und kein Overlay.
3. **Given** fünf Termine und sechs To-dos, **Then** zeigt das Bild 5 Termine und 4 To-dos und „+2 weitere“; das Web-Profil zeigt 3 + 3 und „+5 weitere“.
4. **Given** ein unbekannter Schlüssel, **Then** antwortet der Endpunkt 404; ohne oder mit falschem Token 403; über das Tailnet oder öffentlich nie erreichbar.

---

### User Story 2 – Vorschau in der Web-UI (Priority: P2)

Der Nutzer öffnet `/concierge/?profile=picpak` und sieht seine Karten so, wie der Rahmen sie zeigen würde.

**Independent Test**: Seite öffnen, Tageskarte ansehen, mit dem Server-PNG vergleichen.

**Acceptance Scenarios**:

1. **Given** die Web-UI mit `?profile=picpak`, **Then** ist die Karte 400×300 groß, ohne Aktionen und ohne Fußzeilen-Hinweise; ← → blättern weiter.
2. **Given** eine Beispielkarte, **Then** ergeben Web-Renderer und Server-Renderer dasselbe Bild, Pixel für Pixel (Paritätstest).

---

### User Story 3 – Andere Karten im Rahmen (Priority: P3)

Auch eine Quota-Karte, eine Checkliste oder eine Textkarte lässt sich für den Rahmen rendern.

**Acceptance Scenarios**:

1. **Given** eine Karte mit `text`, `list`, `icon`, `bar`, `kv`, `sep` und `checklist`, **Then** erscheinen alle Elemente untereinander unter dem Kopf, ohne Seitenzahl, ohne `choices`, abgehakte Einträge durchgestrichen.
2. **Given** mehr Inhalt, als in 276 Pixel Höhe passt, **Then** wird er am unteren Rand abgeschnitten, ohne Fehler.

### Edge Cases

- Karte ohne `day.cal` (nicht über den Server): Layout mit Platzhaltern, kein Absturz (wie Spec 013).
- Kaputte Karte oder kein JSON an der CLI → Textkarte bzw. Fehlermeldung mit Exit-Code ≠ 0, nie ein Traceback.
- Pillow fehlt auf dem Server (vor `pocket-update`) → Endpunkt antwortet 503 mit Hinweis; der übrige Server läuft weiter.
- Sehr lange Texte, Emojis, unbekannte Zeichen → gekürzt mit „…“ bzw. Ersatzzeichen, wie im Web.
- Einträge, die keine Objekte sind → übersprungen (Web und Server gleich).

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Es MUSS ein Kartenprofil `picpak-400x300` geben: 400×300 Pixel, 1 Bit, Tileset `std`, Schrift `pocket-8x16`, Kartenprüfung aus `server/cards.py`.
- **FR-002**: Das Profil MUSS reine Darstellung sein: keine Aktionen, kein Overlay, kein Fokus, keine „vorgemerkt“-Marken, kein Hinweis „A Aktionen“, keine Seitenzahl.
- **FR-003**: Die Tageskarte (`day`) und die Ergebniskarte (`day-summary`) MÜSSEN im Layout von Spec 013 erscheinen, mit 9 Listenzeilen nach der Regel oben; „+n weitere“ zählt `more` plus nicht gezeigte Einträge.
- **FR-004**: Der Server MUSS je Liste einer Layout-Karte bis zu 6 Einträge behalten; das Profil 400×240 und die Rückfall-`elements` zeigen weiter 3 und zählen den Rest zu „+n weitere“.
- **FR-005**: Der Server MUSS die Karte im Profil als PNG 400×300 mit Farbtiefe 1 Bit erzeugen, ausschließlich mit den Farben (0,0,0) und (255,255,255), ohne Antialiasing und Dithering.
- **FR-006**: Es MUSS eine CLI geben, die eine Karte aus Datei oder Standardeingabe prüft und als PNG schreibt.
- **FR-007**: Es MUSS einen Endpunkt `GET /internal/render/picpak` geben, nur lokal, mit Card-Token, der die neueste Karte zu einem Schlüssel als PNG liefert.
- **FR-008**: Der Web-Renderer MUSS das Profil ebenfalls zeichnen können; die Web-UI zeigt es mit `?profile=picpak`.
- **FR-009**: Ein Paritätstest MUSS für Beispielkarten (mindestens Tageskarte, Ergebniskarte, eine Elementkarte) prüfen, dass Server-Renderer und Web-Renderer dasselbe Bild ergeben.
- **FR-010**: Pillow MUSS in `server/requirements.txt` stehen.
- **FR-011**: Doku MUSS nachgezogen werden: `docs/karten-dsl.md` (Profile, 1.4), arc42 (Bausteine, Laufzeit, Verteilung, Konzepte, ADR, Risiken, Meilensteine, offene Fragen inkl. Rot/Gelb und Upload über den Broker), Vorlage der Concierge-Rolle, Devlog.
- **FR-012**: Der Upload zum Bilderrahmen-Dienst ist NICHT Teil dieser Spec; die Schnittstelle (PUT, Bearer-Token, PNG 400×300) steht als offener Punkt in arc42 Kapitel 13 und in `contracts/render.md` (Spec 005 wird parallel auf einem eigenen Branch bearbeitet und hier nicht geändert).

### Key Entities

- **Kartenprofil**: Name, Größe, Bedienung ja/nein, Zahl der Listenzeilen der Layout-Karten, Fußzeile ja/nein.
- **Referenzbild**: Beispielkarte (JSON, wie vom Server geprüft) plus erwartetes PNG.

## Success Criteria *(mandatory)*

- **SC-001**: Jedes erzeugte PNG ist 400×300, Modus 1 Bit, enthält nur reines Schwarz und Weiß (pytest).
- **SC-002**: Für alle Referenzkarten stimmen Server-PNG und Web-Renderer Pixel für Pixel überein (pytest und node-Test in der CI).
- **SC-003**: Die Tageskarte im Rahmen hat keine Fußzeile „A Aktionen“ und zeigt bei vielen Einträgen 9 Listenzeilen (pytest).
- **SC-004**: Das Profil 400×240 sieht für Karten mit höchstens 3 Einträgen je Liste aus wie vorher (bestehende Tests bleiben grün).
- **SC-005**: CI (Server, Host) ist grün.

## Betroffene arc42-Kapitel (Verfassung VII)

5 (Bausteine: Renderer-Profil, Server-Renderer, Endpunkt), 6 (Laufzeit: Tageskarte als Bild für den Rahmen), 7 (Verteilung: Pillow im venv), 8 (Konzepte: Profile und Adapter, Parität), 9 (ADR 36), 11 (Risiko: zwei Renderer laufen auseinander), 12 (Meilensteine), 13 (offene Fragen: Upload über Broker, Rot und Gelb, Abruf durch den Rahmen).
