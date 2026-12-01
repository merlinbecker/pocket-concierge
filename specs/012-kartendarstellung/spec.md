# Feature Specification: Kartendarstellung – bildschirmfüllend, dezenter Rahmen, Aktionen statt Knöpfen

> **Status:** umgesetzt, teils ersetzt durch Spec 042 · Stand 2026-12-01  
> Bildschirmfüllend mit dezentem Rahmen gilt. Das Aktionsmenü entfällt mit dem Tile-Raster (Spec 042).

**Feature Branch**: `main` (kein eigener Branch, wie Spec 007 bis 011)

**Created**: 2026-11-29

**Status**: Umgesetzt (2026-11-29); auf echten Geräten zu prüfen (Handy hoch und quer, Laptop, siehe [quickstart.md](quickstart.md))

**Input**: Feedback des Nutzers (über den Concierge): „Inhalt der Karten ist okay, die Darstellung soll besser werden: (1) Die Karte muss so groß werden, wie der Bildschirm ist, damit man sie komplett sieht. Bisher ist sie zu klein. Also skaliert auf die verfügbare Fläche, mit Seitenverhältnis 400×240 und scharf (ganzzahlig, pixelgenau, wo möglich), am Handy hoch und quer. (2) Die Ränder der Karte nicht so schwarz, also ein dezenter, weniger harter Rahmen. (3) Interaktionen (choices) nicht dauerhaft auf der Karte rendern. Die Karte gehört ganz dem Inhalt. Erst ein Button bzw. eine Taste ('Aktionen') blendet die Auswahl ein, z. B. als Overlay oder Leiste, danach wählt man. Gilt auch für das Abhaken der checklist, falls das sinnvoll ist. Bitte prüfen, ob (3) auch fürs Playdate-Profil passt (dort z. B. per A-Taste), und die Karten-DSL bzw. Doku nachziehen.“

## Überblick

Die Web-UI (Spec 007, 010, 011) zeigt Karten im Profil 400×240, 1 Bit. Drei Dinge stören:

1. **Zu klein.** Kopfzeile der Seite, eine 320 px breite Bedienspalte, Innenabstände, ein 6-px-Rahmen und die Liste der letzten Karten nehmen Fläche weg. Dazu rundet `fitScreen` auf normalen Bildschirmen (Pixelverhältnis unter 2) immer auf ganze Vielfache ab, was bis fast die Hälfte der Breite kostet.
2. **Harter Rahmen.** Der 6 px breite, fast schwarze Rahmen wirkt wie ein Gehäuse und lenkt vom Inhalt ab.
3. **Auswahlknöpfe im Inhalt.** Die `choices` stehen als Knöpfe unter dem Inhalt, kosten Zeilen und erzwingen oft Scrollen.

Diese Spec ändert nur die Darstellung und Bedienung im Client. Das Kartenformat (DSL v1) bleibt gleich: `choices` stehen weiter im JSON, sie erscheinen nur als **Aktionen** in einem Overlay statt dauerhaft auf der Karte.

## Clarifications

### Session 2026-11-29 (Vorgaben der koordinierenden Bau-Rolle, nicht neu zu fragen)

- Wie groß? → Die Karte nutzt die größte freie Fläche im Verhältnis 5:3. Hochformat: oben in voller Breite, Bedienung kompakt darunter. Querformat: möglichst bildschirmfüllend, Bedienung als schmale Leiste. Die Liste der letzten Karten wandert in ein Menü. Weiterhin kein Scrollen der Seite (Spec 007, FR-031).
- Scharf? → Ganzzahlige Gerätepixel, wenn das höchstens ungefähr 15 % Größe kostet; sonst stufenlos mit nächstem Nachbarn.
- Rahmen? → Dezent (dünner grauer Rand bzw. leichter Schatten), passend zu Hell- und Dunkelmodus. Der 1-Bit-Inhalt bleibt schwarz-weiß.
- Aktionen? → Die Karte rendert keine `choices` mehr im Inhalt. Ein Knopf „Aktionen“ (Tastatur A bzw. Enter) öffnet ein Overlay über der Karte im 1-Bit-Stil, gezeichnet vom selben Renderer, damit es auf dem Playdate gleich aussieht. ↑↓ wählen, A bestätigen, B schließen. Ohne Aktionen ist der Knopf aus.
- Abwärtskompatibel? → Ja. Format unverändert; `docs/karten-dsl.md` bekommt Version 1.2 mit dem Hinweis „choices erscheinen als Aktionen“.

### Annahmen dieser Spec (vom Plan zu bestätigen)

- **Abhaken läuft auch über Aktionen.** Fokus mit ↑↓ auf einen Punkt der Checkliste, A öffnet die Aktionen; der erste, vorgewählte Eintrag ist „Abhaken“ bzw. „Wieder offen“, darunter die `choices` der Karte. Abhaken ist damit A, A. „Vorgemerkt“ (Spec 006, FR-016) bleibt unverändert. Begründung im Plan.
- **Antippen** eines Checklistenpunkts mit Maus oder Finger setzt den Fokus und öffnet die Aktionen, hakt aber nicht direkt ab (kein versehentliches Abhaken beim Wischen).
- **Kopfzeile der Seite entfällt** in der App-Ansicht. Verbindungsstatus, Profil, Hilfe und Abmelden liegen im Menü; der Verbindungszustand steht wie bisher auch in der Fußzeile der Karte.
- **Texteingabe**: Im Hochformat und auf breiten Bildschirmen direkt sichtbar; in der schmalen Leiste im Querformat hinter einem Knopf „Text“, der das Eingabefeld als Leiste über der Karte einblendet.
- **Playdate-Client** (Lua) wird in dieser Spec nicht umgebaut; er zeigt `choices` weiter im Inhalt. Die Bedienung für das Playdate-Profil wird in der DSL-Doku festgelegt, die Umsetzung ist ein offener Punkt (arc42 Kapitel 13, Spec 006).

## User Scenarios & Testing *(mandatory)*

### User Story 1 – Karte so groß wie der Bildschirm (Priority: P1)

Der Nutzer öffnet die Web-UI am Handy im Hoch- oder Querformat oder am Laptop und sieht die Karte so groß wie möglich und scharf, ohne dass die Seite scrollt.

**Why this priority**: Der Inhalt ist gut, aber zu klein; das ist der Hauptpunkt des Feedbacks.

**Independent Test**: Seite in verschiedenen Fenstergrößen öffnen; die Karte füllt die Breite (Hochformat) bzw. die Höhe (Querformat), die Seite scrollt nicht.

**Acceptance Scenarios**:

1. **Given** ein Handy im Hochformat, **When** die Web-UI geladen ist, **Then** ist die Karte so breit wie der Bildschirm abzüglich eines schmalen Rands, die Bedienung liegt kompakt darunter, die Seite scrollt nicht.
2. **Given** ein Handy im Querformat, **When** die Web-UI geladen ist, **Then** ist die Karte so hoch wie der Bildschirm abzüglich eines schmalen Rands, die Bedienung ist eine schmale Leiste daneben.
3. **Given** ein Laptop-Fenster, **When** es vergrößert oder verkleinert wird, **Then** passt sich die Karte sofort an und bleibt im Verhältnis 5:3.
4. **Given** ein Bildschirm, auf dem ganze Vielfache höchstens 15 % Fläche je Seite kosten, **When** die Karte skaliert wird, **Then** ist jedes Kartenpixel gleich viele Gerätepixel groß; sonst wird stufenlos ohne Glättung skaliert.

---

### User Story 2 – Dezenter Rahmen (Priority: P2)

Die Karte hat einen dünnen, grauen Rand mit leichtem Schatten statt eines schwarzen Gehäuses, im Hell- und Dunkelmodus.

**Independent Test**: Seite im Hell- und Dunkelmodus ansehen.

**Acceptance Scenarios**:

1. **Given** Hellmodus, **Then** ist der Rand der Karte hellgrau mit weichem Schatten; der Inhalt bleibt rein schwarz-weiß.
2. **Given** Dunkelmodus, **Then** ist der Rand dunkelgrau, gut sichtbar gegen den dunklen Hintergrund, ohne harte schwarze Kante.
3. **Given** das Display hat den Tastaturfokus, **Then** ist das am Rand erkennbar (etwas kräftigere Farbe), ohne dass der Rand wieder schwarz und breit wird.

---

### User Story 3 – Aktionen statt Knöpfen auf der Karte (Priority: P1)

Die Karte zeigt nur Inhalt. Hat sie Aktionen, zeigt die Fußzeile den Hinweis „A Aktionen“. Der Knopf „Aktionen“ bzw. A oder Enter öffnet ein Overlay mit den Auswahlen; ↑↓ wählen, A bestätigt, B schließt.

**Independent Test**: Karte mit `choices` öffnen: keine Knöpfe im Inhalt; A öffnet das Overlay, Auswahl wird gesendet; Karte ohne `choices` und ohne Checkliste: Knopf aus.

**Acceptance Scenarios**:

1. **Given** eine Karte mit zwei `choices`, **When** sie angezeigt wird, **Then** erscheinen keine Auswahlknöpfe im Inhalt und die Fußzeile zeigt „A Aktionen“.
2. **Given** dieselbe Karte, **When** der Nutzer A drückt, **Then** erscheint über der Karte ein Overlay „Aktionen“ mit beiden Einträgen, der erste ist vorgewählt.
3. **Given** das offene Overlay, **When** der Nutzer ↓ und A drückt, **Then** wird die zweite Auswahl gesendet (`choose`), das Overlay schließt sich und die Fußzeile quittiert sofort („sende: …“).
4. **Given** das offene Overlay, **When** der Nutzer B oder Escape drückt oder außerhalb des Overlays tippt, **Then** schließt es sich ohne Senden.
5. **Given** eine Karte ohne `choices` und ohne Checkliste (z. B. Statuskarte), **Then** ist der Knopf „Aktionen“ deaktiviert und A tut nichts.
6. **Given** das Overlay ist offen, **When** eine neue Karte per Push ankommt, **Then** schließt das Overlay und die neue Karte erscheint wie bisher.

---

### User Story 4 – Abhaken über Aktionen (Priority: P2)

Auf einer To-do-Karte bewegt ↑↓ den Fokus über die Punkte. A öffnet die Aktionen mit „Abhaken“ (bzw. „Wieder offen“) vorgewählt; A hakt ab und zeigt sofort „vorgemerkt“.

**Acceptance Scenarios**:

1. **Given** eine Checkliste mit Fokus auf einem offenen Punkt, **When** A, A, **Then** wird `check` mit dem Punkt gesendet und der Punkt sofort als vorgemerkt gezeigt (FR-016 aus Spec 006).
2. **Given** ein vorgemerkter oder erledigter Punkt, **When** A, **Then** heißt der erste Eintrag „Wieder offen“; A sendet `uncheck`.
3. **Given** eine Checkliste und `choices` auf derselben Karte, **When** A, **Then** zeigt das Overlay zuerst die Aktion für den fokussierten Punkt, darunter die `choices`.
4. **Given** ein Punkt wird angetippt, **Then** erhält er den Fokus und das Overlay öffnet sich; abgehakt wird erst mit der Auswahl im Overlay.

### Edge Cases

- Sehr kleines Fenster (Karte kleiner als 400×240 CSS-Pixel): stufenlos verkleinert, ohne Glättung; weiterhin kein Scrollen.
- Drehen des Handys: Größe und Leiste passen sich an, das offene Overlay bleibt offen.
- Langer Text einer Auswahl oder eines Punkts im Overlay: auf die Breite des Overlays gekürzt (abgeschnitten).
- Tastatur im Textfeld: A, B, Enter wirken dort als Eingabe, nicht als Taste der Karte (wie bisher).
- Vier `choices` plus Abhaken: fünf Einträge; das Overlay passt in den Inhaltsbereich (196 px).

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Die App-Ansicht MUSS die Karte im Verhältnis 5:3 auf die größte freie Fläche skalieren: Hochformat volle Breite oben, Querformat volle Höhe mit schmaler Bedienleiste daneben. Die Seite DARF NICHT scrollen (Spec 007, FR-031 gilt weiter).
- **FR-002**: Die Skalierung MUSS ganzzahlige Gerätepixel je Kartenpixel nutzen, wenn das höchstens 15 % der Kantenlänge kostet; sonst stufenlos mit nächstem Nachbarn, ohne Glättung.
- **FR-003**: Die Liste der letzten Karten, Verbindungsstatus, Profilhinweis, Tastenhilfe und Abmelden MÜSSEN in einem Menü liegen, das per Knopf geöffnet und geschlossen wird.
- **FR-004**: Der Rahmen der Karte MUSS dezent sein (höchstens 1 px Rand in Grau plus weicher Schatten), mit eigenen Farben für Hell- und Dunkelmodus. Der Karteninhalt bleibt 1 Bit.
- **FR-005**: Der Renderer DARF `choices` NICHT mehr im Inhalt zeichnen. Er MUSS bei Karten mit Aktionen in der Fußzeile rechts den Hinweis „A Aktionen“ zeigen.
- **FR-006**: Der Renderer MUSS ein Overlay „Aktionen“ im 1-Bit-Stil zeichnen können (Kasten mit Rand über dem Inhalt, fokussierter Eintrag invertiert), mit Trefferflächen für Klick und Touch. Bei offenem Overlay zeigt die Fußzeile „↑↓ wählen · A ok · B zurück“.
- **FR-007**: Aktionen einer Karte sind: zuerst „Abhaken“ bzw. „Wieder offen“ für den fokussierten Checklistenpunkt (falls vorhanden), dann die `choices` in ihrer Reihenfolge.
- **FR-008**: Bedienung Web: Knopf „Aktionen“, Taste A oder Enter öffnet bzw. bestätigt; ↑↓ wählt im Overlay; B, Escape oder Rücktaste und Tippen außerhalb schließen. Ohne Aktionen ist der Knopf deaktiviert. ← → blättern nur bei geschlossenem Overlay.
- **FR-009**: Bestätigen im Overlay MUSS dieselben Interaktionen senden wie bisher (`choose`, `check`, `uncheck`, idempotente Kennung) und „vorgemerkt“ sofort zeigen (Spec 006, FR-015, FR-016).
- **FR-010**: Die DSL-Doku MUSS die Darstellung als Aktionen (Version 1.2, ohne Formatänderung) und die Bedienung für Web und Playdate-Profil beschreiben.

### Key Entities

- **Ansichtszustand** (nur im Client): `scroll`, `focus` (Checklistenpunkt), `actions` (`null` oder `{focus}` für das offene Overlay), `pending` (vorgemerkte Punkte).
- **Aktion**: `{type: "choice", choice}` oder `{type: "item", item, action: "check"|"uncheck"}`, berechnet vom Renderer.

## Success Criteria *(mandatory)*

- **SC-001**: Handy hoch: Kartenbreite mindestens 95 % der Bildschirmbreite. Handy quer: Kartenhöhe mindestens 90 % der Bildschirmhöhe. Keine Seite scrollt.
- **SC-002**: Ganzzahlige Skalierung, wann immer sie höchstens 15 % kostet (im Test der Skalierungsfunktion nachgewiesen).
- **SC-003**: Keine Karte zeigt Auswahlknöpfe im Inhalt; jede Auswahl ist mit höchstens zwei Tastendrücken (A, A) bzw. zwei Tipps erreichbar.
- **SC-004**: Server-Tests bleiben grün; Renderer-Tests in node (ohne Browser) prüfen Inhalt ohne Knöpfe, Overlay, Treffer und Skalierung.

## Betroffene arc42-Kapitel

- **Kap. 5 (Bausteinsicht)**: Renderer (Overlay „Aktionen“, Fußzeilenhinweis), Steuerleiste (Layout, Menü, Aktionen-Knopf), Playdate-Input.
- **Kap. 6 (Laufzeitsicht)**: Szenario C und F: Auswahl und Abhaken über „Aktionen“.
- **Kap. 8 (Querschnittliche Konzepte)**: Generische Ansicht: `choices` als Aktionen; Skalierungsregel.
- **Kap. 9 (Architekturentscheidungen)**: neue ADR 34 (Aktionen-Overlay statt Knöpfen, Abhaken über Aktionen, Skalierungsregel).
- **Kap. 12 (Meilensteine)**: Meilenstein 2 und 3 (Playdate-Renderer mit Aktionen).
- **Kap. 13 (Offene Fragen)**: Playdate-Client auf Aktionen umstellen.
- **Außerhalb arc42**: `docs/karten-dsl.md` (1.2, Bedienung), Spec 006 und 007 (Nachträge), Devlog, Backlog.
