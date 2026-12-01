# Feature Specification: Nächtliches Wartungsfenster

> **Status:** umgesetzt · Stand 2026-12-01  
> Gilt unverändert: nächtliches Wartungsfenster mit `pocket-maintenance`, verschiebbar.

**Feature Branch**: `main` (kleines Vorhaben, kein eigener Branch)

**Created**: 2026-11-28

**Status**: Freigegeben (Plan vom Nutzer bestätigt, Verschiebung als Zusatzanforderung)

**Input**: `docs/backlog/erledigt/wartungsfenster.md` und Freigabe des Nutzers: „Wartungsfenster wie geplant umsetzen. Zusätzlich muss die Wartung verschiebbar sein, falls der Nutzer unterwegs ist: aussetzen oder auf ein späteres Datum oder eine spätere Uhrzeit verschieben, für Update, Neustarts und Reboot. Der Concierge muss das per Befehl setzen und wieder aufheben können. Der Status zeigt eine aktive Verschiebung an. Läuft sie ab, gilt wieder der normale Plan.“

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Rollen laufen morgens mit aktuellem Claude Code (Priority: P1)

Die Rollen laufen tagelang durch. Neue Versionen von Claude Code werden zwar im Hintergrund geladen, wirken aber erst nach einem Neustart der Sitzung. Nachts prüft der Server, ob es eine neue Version gibt, und startet nur dann die Rollen neu, die noch die alte Version nutzen.

**Why this priority**: Das ist der Kern des Vorhabens. Ohne ihn bleiben Rollen wochenlang auf alten Versionen.

**Independent Test**: Mit einer Attrappe für Claude Code, die nach dem Update eine neue Version meldet, wird genau die Rolle mit der alten Version neu gestartet, und alte und neue Version stehen im Protokoll.

**Acceptance Scenarios**:

1. **Given** eine Rolle läuft mit Version A und installiert ist nach dem Update Version B, **When** die Wartung läuft, **Then** wird die Rolle neu gestartet und das Protokoll enthält „A → B“.
2. **Given** alle Rollen laufen mit der installierten Version, **When** die Wartung läuft, **Then** wird keine Rolle neu gestartet.
3. **Given** eine Rolle arbeitet gerade (Ausgabe in den letzten Minuten), **When** die Wartung sie neu starten will, **Then** wird der Neustart verschoben und später erneut geprüft. Ist sie nach der letzten Wiederholung noch beschäftigt, bleibt sie bis zur nächsten Nacht unangetastet.

---

### User Story 2 - Wartung verschieben, wenn der Nutzer unterwegs ist (Priority: P1)

Ist der Nutzer auf Reisen und auf den Concierge angewiesen, soll nachts nichts neu starten. Der Concierge setzt per Befehl eine Verschiebung bis zu einem Zeitpunkt (Datum, Uhrzeit oder beides) und kann sie jederzeit wieder aufheben. Während der Verschiebung finden weder Update noch Neustarts noch Reboot statt. Danach gilt automatisch wieder der normale Plan.

**Why this priority**: Ausdrücklich vom Nutzer gefordert. Ohne sie ist die Wartung im Reisebetrieb ein Risiko.

**Independent Test**: Verschiebung setzen, Wartung und Reboot-Prüfung laufen lassen: nichts passiert, das Protokoll nennt die Verschiebung. Verschiebung aufheben oder ablaufen lassen: die Wartung läuft normal.

**Acceptance Scenarios**:

1. **Given** eine Verschiebung bis morgen 20:00, **When** heute Nacht die Wartung oder die Reboot-Prüfung läuft, **Then** passiert nichts außer einem Protokolleintrag.
2. **Given** eine aktive Verschiebung, **When** der Concierge sie aufhebt, **Then** läuft die nächste geplante Wartung normal.
3. **Given** eine Verschiebung, deren Zeitpunkt vorbei ist, **When** die Wartung läuft, **Then** läuft sie normal, und die abgelaufene Verschiebung wird entfernt.
4. **Given** der Concierge gibt einen unlesbaren oder vergangenen Zeitpunkt an, **When** er die Verschiebung setzt, **Then** wird sie abgelehnt, mit einer verständlichen Meldung.
5. **Given** eine aktive Verschiebung, **When** jemand den Status abruft, **Then** sieht er, bis wann verschoben ist.

---

### User Story 3 - Reboot nach Sicherheitsupdates (Priority: P2)

Sicherheitsupdates des Systems laufen automatisch, Kernel-Updates wirken aber erst nach einem Reboot. Verlangt das System einen Reboot, startet der Server nachts zu einer einstellbaren Zeit neu, sofern keine Verschiebung aktiv ist und keine Rolle gerade arbeitet.

**Why this priority**: Wichtig für die Sicherheit, aber seltener nötig als das Claude-Update.

**Independent Test**: Mit gesetzter Reboot-Markierung und Attrappe für den Reboot-Befehl wird genau ein Reboot ausgelöst; ohne Markierung keiner.

**Acceptance Scenarios**:

1. **Given** das System verlangt einen Reboot und keine Rolle arbeitet, **When** die Reboot-Zeit kommt, **Then** startet der Server neu.
2. **Given** das System verlangt keinen Reboot, **When** die Reboot-Zeit kommt, **Then** passiert nichts.
3. **Given** eine Rolle arbeitet über alle Wiederholungen hinweg, **When** die Reboot-Zeit kommt, **Then** wird der Reboot auf die nächste Nacht verschoben.

---

### User Story 4 - Nachtwartung des Concierge (Priority: P2)

Einmal pro Nacht bekommt der Concierge einen Auftrag „Nachtwartung“ in seine Inbox: Tagesrückblick, Gedächtnis pflegen und sichern. Er kommt über den normalen Weg, damit die Quota-Pause gilt.

**Why this priority**: Nützlich für die Pflege, aber unabhängig vom Update.

**Independent Test**: Den Auslöser von Hand starten: In der Inbox des Concierge liegt ein Auftrag mit dem Text „Nachtwartung“.

**Acceptance Scenarios**:

1. **Given** die Nachtwartungs-Zeit kommt, **When** der Auslöser läuft, **Then** liegt ein Auftrag in der Inbox des Concierge, und der Watcher weckt ihn nach den üblichen Regeln. Nachtrag 2026-11-29 (Spec 003, FR-014): Bei Quota-Pause oder Sparbetrieb entfällt die Nachtwartung mit einem Protokolleintrag; sie hat ein Budget.

---

### User Story 5 - Überblick im Status (Priority: P3)

`pocket-status` zeigt zusätzlich je Rolle die laufende Version von Claude Code, die installierte Version, die nächste geplante Wartung, ob ein Reboot aussteht und ob eine Verschiebung aktiv ist.

**Why this priority**: Komfort und Kontrolle, nicht zwingend für den Ablauf.

**Independent Test**: Status mit und ohne Verschiebung bzw. Reboot-Markierung aufrufen und die Zeilen prüfen.

**Acceptance Scenarios**:

1. **Given** eine Rolle mit älterer laufender Version, **When** der Status abgerufen wird, **Then** sind beide Versionen zu sehen.

### Edge Cases

- Das Update schlägt fehl (kein Netz): Protokolleintrag, Vergleich läuft trotzdem mit der vorhandenen Version weiter.
- Für eine Rolle ist keine laufende Version bekannt (vor dem ersten Neustart mit dieser Funktion): Sie gilt als veraltet und wird neu gestartet, sofern sie nicht arbeitet.
- Eine Rolle läuft gar nicht: kein Neustart durch die Wartung, das übernimmt systemd.
- Quota-Pause aktiv: Neustart trotzdem erlaubt, weil ein Neustart keine Quota kostet und der Watcher die Pause weiter respektiert.
- Wartung und Reboot-Prüfung überschneiden sich: Sie laufen nie gleichzeitig; die spätere wartet auf die frühere.
- Verschiebung wird mitten in einer laufenden Wartung gesetzt: Vor jedem Neustart und vor dem Reboot wird erneut geprüft.
- Uhrzeit ohne Datum („08:00“): bezieht sich auf das nächste Vorkommen dieser Uhrzeit.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Das System MUSS einmal pro Nacht zu einer einstellbaren Zeit Claude Code aktualisieren und die installierte Version mit der laufenden Version jeder Rolle vergleichen.
- **FR-002**: Das System MUSS nur Rollen neu starten, deren laufende Version von der installierten abweicht, und dabei alte und neue Version protokollieren.
- **FR-003**: Das System MUSS eine Rolle, die gerade arbeitet, erst nach einer Wartezeit erneut prüfen (Standard: 6 Wiederholungen im Abstand von 10 Minuten) und sie sonst bis zur nächsten Nacht in Ruhe lassen.
- **FR-004**: Das System MUSS einmal pro Nacht zu einer einstellbaren Zeit prüfen, ob das Betriebssystem einen Reboot verlangt, und dann neu starten, wenn keine Rolle arbeitet (gleiche Wiederholungen wie FR-003).
- **FR-005**: Das System MUSS einmal pro Nacht zu einer einstellbaren Zeit einen Auftrag „Nachtwartung“ über den normalen Inbox-Weg an den Concierge legen.
- **FR-006**: Der Concierge MUSS die Wartung per Befehl bis zu einem Zeitpunkt verschieben (Datum und/oder Uhrzeit, auch relativ wie „+3 days“) und die Verschiebung wieder aufheben können, ohne Root-Rechte.
- **FR-007**: Während einer aktiven Verschiebung DÜRFEN weder Update noch Rollen-Neustart noch Reboot stattfinden. Die Nachtwartung des Concierge (FR-005) läuft weiter, weil sie nichts unterbricht.
- **FR-008**: Eine abgelaufene Verschiebung MUSS automatisch wirkungslos sein.
- **FR-009**: Unlesbare oder vergangene Zeitpunkte MÜSSEN abgelehnt werden.
- **FR-010**: `pocket-status` MUSS je Rolle laufende und installierte Version, die nächste Wartung, einen ausstehenden Reboot und eine aktive Verschiebung anzeigen.
- **FR-011**: Alle Zeiten MÜSSEN über die Konfiguration unter `/etc/pocket-concierge/` einstellbar sein und eine zufällige Streuung haben.
- **FR-012**: Die Einrichtung MUSS idempotent über das Host-Setup erfolgen; der Ablauf MUSS lokal ohne echten Server mit Attrappen testbar sein.

### Key Entities

- **Laufende Version einer Rolle**: Version von Claude Code, mit der die Sitzung einer Rolle gestartet wurde.
- **Installierte Version**: Version, die ein Neustart verwenden würde.
- **Verschiebung**: Zeitpunkt, bis zu dem Update, Neustarts und Reboot ausgesetzt sind. Gibt es höchstens einmal; neues Setzen ersetzt die alte.
- **Wartungszeiten**: Nachtwartung, Wartung (Update und Neustarts), Reboot-Prüfung.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Spätestens am Morgen nach einer neuen Version von Claude Code laufen alle nicht beschäftigten Rollen mit dieser Version.
- **SC-002**: Während einer aktiven Verschiebung startet keine Rolle und nicht der Server neu (0 Neustarts).
- **SC-003**: Der Concierge setzt oder hebt eine Verschiebung mit einem einzigen Befehl auf.
- **SC-004**: Eine Rolle wird nie neu gestartet, während sie sichtbar arbeitet; in Tests ist das für jede Kombination aus beschäftigt/frei nachgewiesen.
- **SC-005**: Ein ausstehender Reboot ist spätestens in der folgenden Nacht erledigt, sofern keine Verschiebung aktiv ist.

## Assumptions

- Standardzeiten (Serverzeit): Nachtwartung 03:00, Wartung 04:30, Reboot-Prüfung 05:00, jeweils bis zu 15 Minuten gestreut.
- „Arbeitet gerade“ heißt: Der Gesprächsverlauf der Rolle wurde in den letzten 5 Minuten geschrieben, oder die Sitzung zeigt die Unterbrechen-Anzeige von Claude Code.
- Den Reboot löst die Wartung selbst aus statt `unattended-upgrades`, damit Verschiebung und Beschäftigt-Prüfung auch für den Reboot gelten. Automatische Reboots durch `unattended-upgrades` bleiben ausgeschaltet.
- Das eingebaute Auto-Update von Claude Code bleibt aktiv; das nächtliche Update ist nur eine Absicherung. Entscheidend ist der Versionsvergleich.
- Geänderte Zeiten werden mit `sudo pocket-update` wirksam.
