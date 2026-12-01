# 6. Laufzeitsicht

> Teil der [Architektur nach arc42](README.md). Stand: Gesamtdurchgang 2026-11-30.

Dieses Kapitel zeigt vierzehn Abläufe. Jeder erklärt eine Entscheidung: warum etwas so abläuft und nicht einfacher. Einzelheiten (Pfade, Kopfzeilen, Befehle) stehen im Text unter dem Bild, nicht im Bild. Was gebaut, aber standardmäßig aus ist, steht im ersten Absatz jedes Ablaufs; die Schalter stehen in [Kapitel 7](07-verteilungssicht.md#schalter-und-standardwerte).

| Nr. | Ablauf | Warum | Stand |
| --- | --- | --- | --- |
| 1 | [Sprechen ohne Netz](#ablauf-1-sprechen-ohne-netz) | Nichts geht verloren, auch ohne WLAN | Server gebaut, Playdate-Client nicht auf Hardware erprobt |
| 2 | [Vom Auftrag zur Karte und zurück](#ablauf-2-vom-auftrag-zur-karte-und-zurück) | Der Agent ist entkoppelt, der Server prüft jede Karte | gebaut, heutiger Standardweg |
| 3 | [Eingabe ablegen, einordnen, im Batch abarbeiten](#ablauf-3-eingabe-ablegen-einordnen-im-batch-abarbeiten) | Ablegen wartet auf kein Modell; Arbeit nach Themen, nur mit Quota | gebaut, wirkt mit `PDC_EINGANG_MODE=queue` |
| 4 | [Karten verteilen, Präsenz und überall abhaken](#ablauf-4-karten-verteilen-präsenz-und-überall-abhaken) | Jedes Gerät bekommt nur, was es darf; Abhaken zieht sofort überall mit | gebaut, parallel zum Bestand |
| 4b | [Rabbit R1: koppeln, Tageskarte, Diktat](#ablauf-4b-rabbit-r1-koppeln-tageskarte-diktat) | Ein Gerät ohne Tailnet und Anmeldung, nur mit Geräteschlüssel | gebaut, standardmäßig aus |
| 5 | [Tageskarte auf den Bilderrahmen](#ablauf-5-tageskarte-auf-den-bilderrahmen) | Ein Dienst lädt hoch, ohne das Token zu kennen | gebaut, standardmäßig aus |
| 5b | [Rahmen meldet sich und holt sein Bild](#ablauf-5b-rahmen-meldet-sich-und-holt-sein-bild) | Der Stand der eigenen Weckzeit, kein Zeitplan auf dem Server | gebaut, wirkt mit Abruf-Schlüssel und Quelle im Feeder |
| 6 | [Quota: Pause und geordnet weitermachen](#ablauf-6-quota-pause-und-geordnet-weitermachen) | Nach dem Limit nicht wecken, danach in der richtigen Reihenfolge | gebaut |
| 7 | [Erinnerung ohne Modell](#ablauf-7-erinnerung-ohne-modell) | Pünktlich auch bei Quota-Pause | gebaut |
| 8 | [Nächtliches Wartungsfenster](#ablauf-8-nächtliches-wartungsfenster) | Updates, ohne laufende Arbeit abzubrechen | gebaut |
| 9 | [Anmeldung: Tailnet oder GitHub, dann Seitenrechte](#ablauf-9-anmeldung-tailnet-oder-github-dann-seitenrechte) | Die Herkunft bestimmt die Zone, jede Seite wird geprüft | gebaut |
| 10 | [Broker von außen: Eigentümer ändert direkt](#ablauf-10-broker-von-außen-eigentümer-ändert-direkt) | Unterwegs freigeben ohne zweiten Durchlauf, Gäste bleiben draußen | gebaut |
| 11 | [Geheimnis anfragen, freigeben, nutzen](#ablauf-11-geheimnis-anfragen-freigeben-nutzen) | Die Rolle sieht den Wert nie | gebaut |
| 12 | [GitHub über den Broker: Push mit Freigabe](#ablauf-12-github-über-den-broker-push-mit-freigabe) | Unumkehrbares nur mit dem Nutzer, Token nie bei der Rolle | gebaut, wirkt nach `pocket-github-mode broker` |
| 13 | [Privilegierte Aktion und `pocket-update` unter H1](#ablauf-13-privilegierte-aktion-und-pocket-update-unter-h1) | root nur über Freigabe des Nutzers, gebunden an einen Hash | gebaut, H1 standardmäßig aus |
| 14 | [Sprache transkribieren über den Broker](#ablauf-14-sprache-transkribieren-über-den-broker) | Audio an Mistral, ohne dass pocket-server den Key kennt | gebaut, wirkt mit `PDC_VOXTRAL_ZUGANG` |

**Frühere Nummern** (ältere Specs und Devlog verweisen darauf): 3 → 5, 4 → 6, 5 → 7, 6 → 8, 7 → 9, 8 → 10, 9 → 11, 10 → 13, 11 → 12, 12 „GitHub umstellen“ → Text in 12, 12 „Kartenverteiler“ → 4, 13, 14 und 15 → 3. Die Buchstaben der frühesten Szenarien: A, B (Upload) → 1; B, C, F, H, L → 2; M → 5; D, D2, D3 → 6; J → 7; G → 8; T, I, N, K, U → 9; V → 10; O, P, R, S, E → 11; Q, Q2 → 13.

## Eingabe und Karten

### Ablauf 1: Sprechen ohne Netz

**Warum:** Die Playdate hat oft kein WLAN, und die App läuft nur im Vordergrund. Deshalb bekommt jede Aufnahme sofort eine ID und wartet in der Outbox; hochgeladen wird in nummerierten Stücken, die der Server idempotent annimmt, und quittiert wird erst, wenn der Eintrag dauerhaft in der Queue liegt, noch bevor ein Modell beteiligt ist (Verfassung III, [Spec 002](../../specs/002-eingangs-queue/spec.md)).

```plantuml
@startuml
!include stil.puml
autonumber
hide footbox
actor "Nutzer" as N
participant "Playdate\n(Recorder, Outbox)" as P
participant "Gateway" as G
database "Queue" as Q
N -> P : A halten, sprechen
P -> P : WAV, auf 8,8 kHz\nherunterrechnen
P -> P : Aufnahme mit ID\nin die Outbox
P --> N : „wartet auf Netz“
... WLAN da, App läuft ...
P -> G : Was liegt schon vor?
G --> P : vorhandene Stücke
loop fehlende Stücke
  P -> G : Stück n
end
P -> G : fertig
G -> Q : Eintrag „received“
G --> P : Quittung „abgelegt“
note over P, G
  Abbruch: beim nächsten Mal
  ab Schritt 5 weiter, doppelte
  Stücke schaden nicht.
end note
@enduml
```

Pfade: `GET /rec/{id}` (vorhandene Chunks), `PUT /rec/{id}/chunk/{n}`, `POST /rec/{id}/done`. Danach geht es weiter wie in Ablauf 2. Die Playdate holt Karten selbst mit `GET /inbox?since=`, die Web-UI bekommt sie per SSE.

### Ablauf 2: Vom Auftrag zur Karte und zurück

**Warum:** Der Concierge ist eine Claude-Code-Sitzung, kein Request-Handler. pocket-server gibt den Auftrag deshalb über die Inbox ab und meldet sofort Zwischenstände; der Watcher weckt den Concierge nur, wenn keine Quota-Pause besteht. Karten kommen nur über `pocket-card` zurück, und der Server prüft jede: Kaputtes wird repariert oder zur Textkarte, nie zum Absturz. Eine Karte mit gleichem Schlüssel ersetzt die alte, deshalb kann die Oberfläche beim Abhaken sofort „vorgemerkt“ zeigen.

```plantuml
@startuml
!include stil.puml
autonumber
hide footbox
actor "Nutzer" as N
participant "Web-UI\noder Playdate" as W
participant "pocket-server" as S
participant "Inbox" as I
participant "Concierge" as C
N -> W : sprechen
W -> S : Audio\n(Ablauf 1)
S -> S : Sprache → Text
S --> W : „Verstanden“
S -> I : Auftrag\nmit Job-ID
S --> W : „übergeben“
I -> C : Watcher weckt\n(außer in der\nQuota-Pause)
C -> C : Thema erkennen,\nTo-do eintragen
C -> S : Karte zum Job
S -> S : prüfen,\nreparieren, sonst\nTextkarte
S --> W : Karte\n„Heute: To-dos“
== Bedienen ohne Sprache ==
N -> W : „Abhaken“
W -> W : sofort\n„vorgemerkt“
W -> S : Interaktion
S -> I : Auftrag mit\nKartenkontext
I -> C : Watcher weckt
C -> S : Karte mit\ngleichem Schlüssel
S --> W : ersetzt\ndie alte Karte
@enduml
```

Einzelheiten zu den Schritten:

- **Beispiel** (früher Szenario F): Der Nutzer sagt „Ich muss noch die Spülmaschine ausräumen“. Der Concierge erkennt das Thema To-dos, trägt den Punkt in die Tagesliste (`todos.md`) ein und schickt die Tageskarte mit allen offenen To-dos zum Abhaken; auf Nachfrage stattdessen die Tagesübersicht mit Datum, Terminen und To-dos. Abhaken: Punkt fokussieren, A (Aktionen), A („Abhaken“); der Concierge bekommt „erledigt: Spülmaschine“.
- **Web-POC** (früher Szenario H, [Spec 007](../../specs/007-web-poc/spec.md)): Die Web-UI (400×240) nimmt bei gehaltener Leertaste per `MediaRecorder` auf, wandelt in 16 kHz PCM und lädt Stücke à 32 KB hoch (`PUT /rec/{id}/chunk/{n}`, `POST /rec/{id}/done` mit `format s16le`). Seit [Spec 008](../../specs/008-zugang-von-aussen/spec.md) nutzt die Web-UI eigene Pfade statt `X-Token` (seit [Spec 011](../../specs/011-frontdoor/spec.md) unter `/concierge/api/…`): im Tailnet allein mit der Tailscale-Identität, öffentlich mit GitHub-Sitzung (Ablauf 9); die Geräte-API bleibt mit Geräte-Token. Die Spracherkennung läuft lokal oder über Mistral (Voxtral), dorthin geht Audio nur bei `PDC_STT=voxtral`. Der Auftrag geht per `pocket-inbox --to concierge --from web` (Job-ID, Text, Anleitung), die Karte kommt per `pocket-card --job {id}` (localhost, Karten-Token), an die Web-UI per SSE. Interaktionen gehen als `POST /interaction` (z. B. `check`, Eintrag) und landen als Auftrag mit Kartenkontext beim Concierge; er antwortet mit `pocket-card` und gleichem `key`.
- **Bedienen ohne Sprache** (früher Szenario C): Seit [Spec 012](../../specs/012-kartendarstellung/spec.md) stehen die Auswahlen (z. B. „Erledigt / Verschieben / Details“) nicht mehr auf der Karte, sondern erscheinen erst nach A (bzw. „Aktionen“) als Overlay; ▼ und A wählen, B schließt. Das gilt gleich für Playdate und Brille. Die Interaktion wird ein neuer Eintrag in derselben Session, die Antwort eine Folgeansicht.
- **Tageskarte mit Abschluss** (früher Szenario L, [Spec 013](../../specs/013-karte-heute/spec.md)): Der Concierge schickt für den Tag nur Daten, `{"layout":"day","day":{date, phase, daytype, theme, week, events, todos, more}}`. Der Server kürzt (je 6, Rest in `more`), ergänzt `day.cal`, setzt den Schlüssel `heute-<Datum>` und erzeugt Rückfall-`elements` (je 3); der Renderer gestaltet. Die Web-UI zeigt das feste Layout „Heute“, die Playdate (später) dieselbe Karte und bis zur Umsetzung die `elements`; dort wandern ▲ ▼ bzw. die Kurbel (je 40° ein Schritt) durch die To-dos, A, A hakt ab ([Spec 028](../../specs/028-tageskarte-playdate-r1/spec.md) A). Abgehakt wird mit `POST /interaction check t1`, der Concierge schickt die aktualisierte Tageskarte mit gleichem Schlüssel. Abends schickt er dieselbe Karte als Abschluss: `{"layout":"day","day":{…, phase:"abend", events, done, postponed, now}}` mit Schlüssel `heute-<Datum>` (Spec 041, ADR 77). In Phase `abend` und mit `done`/`postponed` zeigen alle Geräte statt der To-dos den nächsten Termin, ERLEDIGT, VERSCHOBEN und GERADE DRAN; eine eigene Abendkarte (`day-summary`, `abend-<Datum>`) gibt es nicht mehr, alte Lieferungen landen als `heute-<Datum>`.
- **Mit Eingangs-Queue und Kartenverteiler** (Zielbild V2, gebaut, hinter Schaltern): Mit `PDC_EINGANG_MODE=queue` legt pocket-server die Eingabe zuerst in die Eingangs-Queue (Ablauf 3), der Concierge zieht sie als Batch; Karten gehen über den Kartenverteiler an die Geräte (Ablauf 4). Standard bleibt der Weg im Bild.

### Ablauf 3: Eingabe ablegen, einordnen, im Batch abarbeiten

**Warum:** Das Versprechen „abladen, später abarbeiten“ hält nur, wenn das Ablegen an nichts hängt, was ausfallen oder Quota kosten kann. Deshalb speichert die Eingangs-Queue zuerst (eine Transaktion, Token-Muster schon maskiert) und quittiert sofort, nur am Gerät, von dem die Eingabe kam. Erst danach transkribiert pocket-server und ordnet die Triage mit einem kleinen Modell ein. Der Concierge wird nicht geweckt, sondern bekommt nach einem Sammelfenster einen Hinweis und zieht ein Thema als Batch, nur wenn Quota da ist. Knöpfe auf der Quittung erledigt die Queue selbst, ohne Concierge und ohne Quota ([Spec 024](../../specs/024-eingangs-queue-triage/spec.md), [Spec 025](../../specs/025-quittung-am-geraet/spec.md); gebaut, wirkt erst mit `PDC_EINGANG_MODE=queue`).

```plantuml
@startuml
!include stil.puml
autonumber
hide footbox
participant "Gerät" as G
participant "pocket-\nserver" as S
participant "Eingangs-\nQueue" as Q
participant "Triage\n(Haiku)" as T
participant "Concierge" as C
G -> S : Text bzw.\nAufnahme fertig
S -> Q : ablegen
Q -> Q : speichern,\nmaskieren
Q --> G : „Abgelegt“, nur\ndieses Gerät
opt Sprache
  S -> Q : Transkript
end
alt Quota da
  Q -> T : Text, Themen,\nRollen
  T --> Q : JSON (geprüft)
else Pause
  Q -> Q : wartet
end
Q --> G : „Thema X, Platz n“
Q -> C : Hinweis nach\nSammelfenster
C -> Q : claim
Q --> C : Batch: dringend\nzuerst, sonst ein Thema
loop je Eintrag
  C -> Q : done bzw. park
end
== Knopf auf der Quittung ==
G -> Q : „Parken“ (über\nKartenverteiler)
Q --> G : neue Fassung,\nnur dort
@enduml
```

Einzelheiten:

- **Ablegen und Quittung:** pocket-server gibt Text, Sprache, Interaktionen und Erinnerungs-Nachträge an `submit_input` (`server/eingang_client.py`). Die Quittung ist eine Karte mit Schlüssel `eingang-<id>`, Typ `eingang`, Quelle `dienst:pocket-eingang`, und `an_geraet`: pocket-server kennt das Gerät aus dem Geräteschlüssel bzw. Gerätecookie (`/v1/intern/pruefen`). Ohne bekanntes Gerät (Bestandstoken, Browser ohne Gerätecookie) geht sie an alle Geräte mit Typ `eingang` AN. Fehlt die Queue, nimmt pocket-server den heutigen Weg (Ablauf 2).
- **Triage:** `claude -p` mit Haiku, ohne Werkzeuge, MCP und gespeicherte Sitzung, Eingabe per stdin, festes Schema. Kaputtes JSON, Fehler oder Zeitüberschreitung ergeben die Rückfall-Einordnung („allgemein“, Art nach Regeln). Interaktionen und Erinnerungs-Nachträge werden ohne Modell eingeordnet und bekommen keine Karte. Bei Quota-Pause wartet die Triage, die Quittung bleibt.
- **Batch:** Der Hinweis geht per `pocket-inbox` an den Concierge (dringend sofort, sonst nach dem Sammelfenster); der Watcher weckt nur ohne Pause. `pocket-queue claim` antwortet bei Pause mit Exit 75, im Sparbetrieb nur mit Dringendem. Solange ein Batch offen ist, kommt kein neuer Hinweis; ein Eintrag, der länger als 4 Stunden in Arbeit steht, kommt zurück (nach dem dritten Mal „Fehler“). Eingriffe auf `/eingang/` (umordnen, parken, zusammenlegen) wirken auf den nächsten `claim`.
- **Knöpfe** (Spec 025): wartend „Dringend“/„Normal“, „Parken“, „Zurückziehen“; geparkt oder Fehler „Einreihen“, „Zurückziehen“; in Arbeit und erledigt keine. Der Kartenverteiler gibt Antworten auf Karten von `dienst:pocket-eingang` an `POST /v1/karten/antwort` der Queue (Rückkanal, `PKK_ANTWORT_ZIELE`), einmal je Fassung; im Bestandsweg erkennt pocket-server Knöpfe `eingang:*` selbst. Ein veralteter Knopf ändert nichts, die Karte zeigt den aktuellen Stand.

### Ablauf 4: Karten verteilen, Präsenz und überall abhaken

**Warum:** Rollen sollen nichts über Geräte wissen, und vertrauliche Karten dürfen nie auf ein Gerät über seiner Freigabe. Deshalb entscheidet der Kartenverteiler je Gerät (Matrix, Vertraulichkeit) und rendert je Profil einmal. Wird ein Gerät aktiv, holt er fehlende aktuelle Karten bei der Quelle, statt allen Geräten ständig alles zu pushen. Beim Abhaken merkt er den Eintrag sofort für alle Geräte vor, auch wenn die Rolle gerade in der Quota-Pause ist; die Rolle bestätigt später und hat das letzte Wort ([Spec 023](../../specs/023-kartenverteiler/spec.md); gebaut, parallel zum Bestand).

```plantuml
@startuml
!include stil.puml
autonumber
hide footbox
participant "Concierge" as C
participant "Karten-\nverteiler" as K
participant "Playdate\n(Abruf)" as P
participant "Web\n(SSE)" as W
participant "PicPak-\nAdapter" as F
C -> K : Karte\n(pocket-card)
K -> K : Quelle aus cgroup,\nMatrix, Freigabe
K -> W : sofort (SSE\nverbunden)
P -> K : Abruf nach\nPause (aktiv)
K -> C : heute-T fehlt:\nbitte liefern
C -> K : Tageskarte
K --> P : Karte (sonst nach\n90 s die letzte)
K -> F : anstoßen
F -> F : 5 s, 60 s, Hash;\nSchatten oder Upload
== Abhaken ==
P -> K : check t1
K -> K : vormerken,\nFassung n+1
K -> W : sofort
K -> F : anstoßen
K -> C : Interaktion\n(einmal)
C -> K : bestätigte Karte
@enduml
```

Einzelheiten: **Präsenz und Aktualisierungsprofile:** Ein Gerät gilt als verbunden bei offenem SSE-Strom, Abruf in den letzten 120 s oder bekanntem Weckplan (`next_poll_eta`). Profil `live` (Web, Playdate): Push sofort, solange verbunden; nicht verbundene bekommen nichts gepusht, nur beim Abruf den Stand. Profil `zeitplan` (PicPak): wenige Zeitpunkte am Tag (Standard 05:30, 12:00, 18:00) mit Rotation der Kartentypen. **Prüfung beim Abruf** (Spec 039): Jede Meldung eines Geräts (`/inbox`, Verbinden von `/events` und danach höchstens alle 5 min, Bild-Abruf des Rahmens) prüft die Tageskarte: Phase, vergangene Termine und „Gerade dran“ rechnet der Kartenverteiler selbst aus (abgeleitete Fassung, höchstens eine je Minute), fehlenden Inhalt fordert er je Anlass höchstens einmal an (Regeln `PKK_AUFFRISCHEN`, Standard `heute=heute-{T},abschluss=heute-{T}@19:00`: Tageskarte 1 je Tag, „Abschluss für heute-T“ ab 19:00 1 je Tag, solange die Karte kein `done`/`postponed` trägt (Spec 041), „Termine nachfüllen“ höchstens stündlich). Die Antwort wartet nie darauf; das Gerät zeigt bis dahin die letzte vorhandene Karte. Es gibt keinen Timer dafür. Geräte sprechen nur mit pocket-server (`/inbox`, `/events`, `/interaction`), der je nach Weiche (`PDC_KARTEN_MODE`, Standard `parallel`) an den Kartenverteiler weiterreicht. Vertrauliche Karten werden zurückgehalten (Grund im Verlauf), sinkt die Freigabe eines Geräts, bekommt es `entfernt`. Die Antwort an den Concierge läuft über `/internal/karten/interaktion` in die bestehende Auftragsschlange (Quota-Pause, Erinnerungswerte); andere Rollen bekommen sie per `pocket-inbox`. Der PicPak lädt im Standard nur im Schatten (rendern, Hash, Verlauf); hochgeladen wird erst nach `POCKET_CONCIERGE_KARTEN_PICPAK=upload`.

**Auswahl und Aufräumen seit Spec 040** (ADR 74, 76): In der Auswahl fragt die Matrix nur noch `heute` (seit Spec 041; `abend` geht an kein Gerät mehr); jeder andere Typ geht an alle interaktiven Geräte (Overlay) und an keinen Bilderrahmen, Vertraulichkeit, Sperre und Zielgerät gelten weiter. Beim Start und alle 6 Stunden löscht der Kartenverteiler Fassungen und Zustellungen, die älter als 7 Tage sind, außer dem, was an Geräten hängt; Bilder speichert er nicht, der PicPak-Adapter merkt sich nur das zuletzt gelieferte je Gerät im Speicher. Jeder Lauf mit Löschungen steht als `aufgeraeumt` im Protokoll, dessen Kette davon unberührt bleibt.

### Ablauf 4b: Rabbit R1: koppeln, Tageskarte, Diktat

**Warum:** Der R1 ist nicht im Tailnet und kann sich nicht anmelden. Deshalb ist der Geräteschlüssel der einzige Nachweis: Er kommt im Fragment des QR-Codes aufs Gerät (nie zum Server als URL, nie ins Protokoll), und von außen gilt nur er, hinter zwei Schaltern des Nutzers (ADR 66). Alles andere läuft wie bei Web und Playdate: Karten vom Kartenverteiler, Eingaben über pocket-server und die Weiche zur Eingangs-Queue ([Spec 028](../../specs/028-tageskarte-playdate-r1/spec.md) B; gebaut, nicht am Gerät erprobt).

```plantuml
@startuml
!include stil.puml
autonumber
hide footbox
actor "Nutzer" as U
participant "R1\n(Creation)" as R
participant "Frontdoor\n+ pocket-server" as S
participant "Karten-\nverteiler" as K
U -> K : Gerät „R1“ anlegen\n(/karten/, Tailnet)
U -> R : QR scannen\n(/r1/#k=pkd_…)
R -> R : Schlüssel speichern,\nFragment entfernen
R -> S : GET /events\nX-Token: pkd_…
S -> K : Schlüssel prüfen,\nStrom durchreichen
K --> R : Tageskarte
== Abhaken ==
R -> S : POST /interaction\ncheck t1
S -> K : weiter wie Ablauf 4
== Diktat ==
R -> S : PUT /rec/…/chunk/n,\nPOST …/done (s16le)
S -> S : submit_input\n(Queue oder Inbox)
@enduml
```

### Ablauf 4c: Playdate koppeln per Gerätecode

**Warum:** Die App kommt aus der CI eines öffentlichen Repos, also darf im Build weder Serveradresse noch Schlüssel stehen. Der Playdate kann kein Tailscale und hat keine Kamera für einen QR-Code. Deshalb gibt der Nutzer am Gerät nur die Adresse ein; den Schlüssel holt sich die App selbst, sobald der Eigentümer den angezeigten Code auf `/karten/` bestätigt hat. Wer von außen eine Kopplung startet, bekommt ohne diese Bestätigung nichts; der Code allein reicht nicht zum Abholen ([Spec 037](../../specs/037-playdate-build-kopplung/spec.md), ADR 72; nicht am Gerät erprobt).

```plantuml
@startuml
!include stil.puml
autonumber
hide footbox
actor "Nutzer" as U
participant "Playdate\n(App)" as PD
participant "Frontdoor\n+ pocket-server" as S
participant "Karten-\nverteiler" as K
U -> PD : Serveradresse eingeben\n(Tastatur)
PD -> S : POST /geraet/v1/kopplung\n{art: playdate, name}
S -> K : weiter (Bremse:\n6/min, 5 offen, 10/h)
K --> PD : kopplung (Geheimnis),\ncode, ablauf, intervall
PD -> PD : Code groß zeigen
loop alle intervall Sekunden
  PD -> S : POST …/abholen {kopplung}
  S -> K : weiter
  K --> PD : 202 offen
end
U -> K : Code bestätigen\n(/karten/, nur Eigentümer)
PD -> S : POST …/abholen {kopplung}
K --> PD : 200 schluessel pkd_…\n(genau einmal)
PD -> PD : Adresse und Schlüssel\nim Datastore
PD -> S : GET /inbox\nX-Token: pkd_…
@enduml
```

Läuft der Code ab (410), holt die App einen neuen. „Neu koppeln“ im Systemmenü löscht Schlüssel und Karten, „Server ändern“ auch die Adresse. Ein gesperrtes Gerät bekommt `401` und zeigt „Schlüssel ungültig“.

### Ablauf 5: Tageskarte auf den Bilderrahmen

**Warum:** Der E-Ink-Rahmen holt sein Bild selbst bei einem fremden Dienst ab. Hochladen braucht dort ein Token, und das soll kein Prozess auf dem Server außer dem Broker kennen. Deshalb lädt ein eigener Dienst mit eigener Identität über den Broker hoch, nur wenn sich das Bild geändert hat und höchstens einmal pro Minute, und meldet einen dauerhaften Fehler nur einmal ([Spec 014](../../specs/014-profil-picpak/spec.md), [Spec 020](../../specs/020-bilderrahmen-upload/spec.md), standardmäßig aus). Gezeigt ist `pocket-frame-push`; nach `POCKET_CONCIERGE_KARTEN_PICPAK=upload` macht dasselbe der PicPak-Adapter des Kartenverteilers mit Identität `dienst:pocket-karten` und denselben Regeln (Ablauf 4).

```plantuml
@startuml
!include stil.puml
autonumber
hide footbox
participant "Concierge" as C
participant "pocket-\nserver" as S
participant "pocket-\nframe-push" as F
participant "Broker" as B
participant "Rahmen-\nDienst" as D
participant "E-Ink-\nRahmen" as R
C -> S : Tageskarte
loop alle 5 s
  F -> S : neueste\nKarte?
end
F -> F : PNG rendern;\nHash gleich\n→ nichts
F -> F : 60 s seit\nErfolg, keine\nSperrfrist?
F -> B : hochladen\nohne Token
B -> B : Identität,\nFreigabe, Ziel
B -> D : mit Token
D --> B : 200 / 429
B --> F : Status
alt Fehler
  F -> F : Sperrfrist\nbzw. Backoff
else versiegelt, keine Freigabe
  F -> C : einmal Hinweis
end
D --> R : Bild beim\nnächsten Abruf
@enduml
```

**Auswahlregel:** Rahmentag T = Datum von „jetzt minus 05:30“ (Ortszeit der Instanz); es gilt die neueste Karte mit Schlüssel `heute-T`, auch zum Abschluss (letzte Uploadzeit, Spec 030), dann in Phase abend (Spec 041); gibt es keine, bleibt das Bild. Hochgeladen wird nur zu festen Zeiten (Spec 027, 030; Standard Start 05:30, stündlich 06:00–18:00, Abschluss 19:00, nachts nichts): Jede Uploadzeit öffnet ein Fenster bis zur nächsten, darin höchstens ein erfolgreicher Upload; fehlt die Karte noch oder scheitert der Upload, holt der Dienst ihn im Fenster nach (Sperrfristen gekappt auf das Fensterende, außer `Retry-After`). Der Server zeichnet sie im Profil `picpak-400x300` als PNG (`picpak.render_png`, SHA-256); hochgeladen wird es mit „Stand HH:MM“ (Uploadzeit) rechts in der Fußzeile, verglichen wird ohne diesen Stempel (Spec 036); eine Karte ohne eigene Tagesphase bekommt die Phase der Ansicht (Start morgen, Abschluss abend, sonst mittag; `cards.phase_at`), zum Abschluss auch eine Karte mit eigener Phase (Spec 041).

Einzelheiten: `pocket-frame-push` liest `pdc.db` nur lesend (`SELECT` der neuesten Karte) und ruft `pocket-secret http <zugang> PUT …/frames/{frame_id}/image?dither=none -v` über `role.sock` auf. Der Broker erkennt die Identität `dienst:pocket-frame-push` aus der cgroup `system.slice/pocket-frame-push.service`, prüft Freigabe und Ziel-Bindung und setzt das Bearer-Token aus OpenBao ein (nur beim Broker). Der Dienst antwortet mit `200 {etag, applied_at, next_poll_eta}` bzw. `429 Retry-After`.

| Ergebnis | Verhalten des Dienstes |
| --- | --- |
| 200 | Hash, Zeit und Ergebnis in `frame-push.json` |
| 429 | Sperrfrist = `Retry-After` |
| 5xx, Netz, Broker fehlt | Backoff 1, 2, 4 … 30 min |
| versiegelt (75) bzw. keine Freigabe (77) | bei `no_grant` einmal `pocket-secret request <zugang> --dauer unbefristet`; einmal `pocket-inbox` „Bilderrahmen wartet …“ an den Concierge, bis zum nächsten Erfolg nicht erneut |

Seit Spec 039 kann der Rahmen sein Bild auch selbst abholen (Ablauf 5b); dann entfällt dieser Ablauf (`POCKET_CONCIERGE_KARTEN_PICPAK=pull`).

Um 05:30 wechselt der Rahmentag und beginnt das erste Fenster: Eine Tageskarte, die schon in der Nacht kam, erscheint dann; bis dahin bleibt die Tageskarte des Vortags. Nach dem Entsperren des Tresors (Ablauf 11) lädt der Dienst beim nächsten Versuch (höchstens 5 Minuten) nur das neueste Bild hoch.

Vorschau ohne Rahmen: `/concierge/?profile=picpak` zeigt dieselbe Karte im Browser, pixelgleich.

### Ablauf 5b: Rahmen meldet sich und holt sein Bild

**Warum:** Der Concierge wird nie von selbst oder nach Uhrzeit tätig; Auslöser ist immer, dass sich ein Gerät meldet (Vorgabe des Nutzers). Der Rahmen meldet sich beim PikPakFeeder, also fragt der Feeder in diesem Moment bei uns nach. So zeigt der Rahmen den Stand seiner eigenen Weckzeit, und der Server braucht weder einen Upload-Zeitplan noch den Push-Zugang im Broker. Der Abruf-Schlüssel öffnet nur das Bild, das ohnehin an der Wand hängt ([Spec 039](../../specs/039-karte-bei-abruf/spec.md), [Vertrag](../../specs/039-karte-bei-abruf/contracts/picpak-pull.md), ADR 73; gebaut, wirkt erst mit Abruf-Schlüssel und Quelle im Feeder).

```plantuml
@startuml
!include stil.puml
autonumber
hide footbox
participant "Rahmen" as R
participant "Feeder" as F
participant "pocket-\nserver" as S
participant "Karten-\nverteiler" as K
participant "Concierge" as C
R -> F : aufwachen
F -> S : Bild?\n(Schlüssel,\nETag, Weckzeit)
S -> K : weiter
K -> K : Tageskarte\nprüfen
opt Inhalt fehlt
  K ->> C : einmal je\nAnlass
end
K -> K : Ansicht
K --> F : PNG oder 304\n(≤ 4 s)
F --> R : Bild bzw.\nzuletzt geholtes
@enduml
```

Einzelheiten: `GET /geraet/v1/picpak/bild` mit `Authorization: Bearer pkd_…`, optional `If-None-Match` und `X-Next-Poll-Eta` (ISO 8601). Antworten: 200 PNG 400×300 mit `ETag` (SHA-256 ohne Stempel „Stand HH:MM“) und `X-PKK-Ansicht`, 304 bei gleichem ETag, 204 ohne Karte, 401 bei falschem Schlüssel, 404 ohne die Schalter aus ADR 66, 429 mit `Retry-After` aus der Frontdoor (6/min, Burst 3). Ansicht: Abschluss (`abend`, Abendkarte), wenn jetzt ≥ letzte Zeit des Profils (Standard 19:00) oder wenn die nächste Weckzeit nach dem nächsten Tageswechsel liegt und jetzt Phase „abend“ ist; sonst die Ansicht des Zeitfensters (erste Zeit morgen, sonst mittag). Höchstens ein Rendern je Rahmen und 30 s. Der Abruf setzt die Präsenz (Weckzeit) und steht in `pocket-status` („letzter Abruf“, Warnung nach 3 h im Tagesfenster). Fällt unser Server aus oder antwortet nicht binnen 4 s, zeigt der Rahmen das zuletzt geholte Bild.

## Betrieb: Quota und Zeitsteuerung

### Ablauf 6: Quota: Pause und geordnet weitermachen

**Warum:** Alle Rollen teilen sich eine Quota. Ist das Limit erreicht, ist jeder Weckversuch verschwendet; Aufträge sollen aber weiter angenommen werden. Nach dem Reset kommen zuerst dringende Aufträge dran, dann die unterbrochene Rolle, und ein erneutes Limit bricht die Reihe sofort ab ([Spec 003](../../specs/003-quota-management/spec.md), umgesetzt).

```plantuml
@startuml
!include stil.puml
autonumber
hide footbox
participant "Rolle A\n(arbeitet)" as A
participant "pocket-quota" as Q
participant "pocket-watch" as W
participant "Rolle B\n(dringender\nAuftrag)" as B
A -> A : Limit erreicht,\nReset-Zeit im Verlauf
W -> Q : scan
Q -> Q : Pause bis Reset + 2 min,\nA unterbrochen
note over W : keine Weckversuche
W -> Q : Auftrag vom Gerät
Q --> W : Karte „abgelegt,\nnach dem Reset“
... Reset erreicht ...
W -> Q : Wer zuerst?
Q --> W : B dringend, dann A
W -> B : „Aufträge in deiner Inbox“
W -> Q : neue Limit-Meldung?
alt neues Limit
  Q -> Q : Pause verlängern,\nReihe abbrechen
else weiter
  W -> A : „Limit zurückgesetzt,\nbitte mach weiter“
end
@enduml
```

Einzelheiten: Die Rolle schreibt den Limit-Eintrag in ihren Verlauf (jsonl: `usage_limit_reached`, `resetsAt`, `five_hour`). Der Watcher ruft in jedem Durchlauf `pocket-quota scan` auf, bestätigt Geräte-Aufträge während der Pause mit `ack-paused`, wartet gezielt bis zum Pausenende, holt die Reihenfolge mit `wake-plan --after-pause` und prüft vor jedem weiteren Wecken mit `scan --pane`. Ohne Reset-Zeit im Verlauf liest `pocket-quota` die Meldung im Terminal (`resets 8am (UTC)`), sonst gilt eine pauschale Pause. Im Sparbetrieb (Woche ≥ 95 % laut Statuszeile) weckt der Watcher nur Rollen mit dringenden Aufträgen.

**Queue und Quota** (früher Szenario D, [Spec 002](../../specs/002-eingangs-queue/spec.md)): Der Agent holt einen Batch (z. B. Idee 1 und 2), gruppiert nach Projekt und bearbeitet. Reicht die Quota, werden beide „done“ und es entstehen Ansichten und Lagebild. Ist sie aufgebraucht, wird der Rest „parked“ (Grund `quota`), der Agent pausiert bis zum Reset, und neue Ideen werden weiter abgelegt. Nachts startet der Scheduler die Wartung: Tagesverlauf lesen, zusammenfassen, Gedächtnis pflegen, den nächsten Tag planen.

**Warnung vor dem Wochenlimit** (früher Szenario D3): `pocket-quota statusline` speichert bei jeder Antwort einer Rolle die Prozentwerte aus der Statuszeile. `pocket-quota.timer` sieht alle 5 Minuten nach: Ab 80 % der Woche legt er einmal je Woche einen Auftrag „Quota-Warnung“ beim Concierge ab (Stand, Reset der Woche, größte Verbraucher als Schätzung), ab 95 % dringend mit Sparbetrieb. Der Concierge informiert den Nutzer und schickt auf Wunsch die Quota-Karte. Dieselbe Karte hält der Timer mit Schlüssel `quota` aktuell.

### Ablauf 7: Erinnerung ohne Modell

**Warum:** Eine Erinnerung muss pünktlich kommen, auch wenn der Concierge in der Quota-Pause steckt oder beschäftigt ist. Deshalb liegt der Wecker außerhalb des Modells, legt die fertige Karte gleich mit ab und schickt notfalls selbst eine Rückfallkarte; Antworten wie „In 1 Stunde“ führt der Server ohne Modell aus ([Spec 009](../../specs/009-erinnerungen/spec.md)).

```plantuml
@startuml
!include stil.puml
autonumber
hide footbox
participant "pocket-\nremind" as P
participant "Inbox" as I
participant "Concierge" as C
participant "pocket-\nserver" as S
participant "Web-UI" as U
P -> P : jede Minute:\nfällig?
P -> I : dringend, mit\nfertiger Karte
P -> P : „zugestellt“
alt Quota-Pause
  P -> S : sofort\nRückfallkarte
else keine Pause
  I -> C : Watcher\nweckt
  C -> S : Karte, gleicher\nSchlüssel
  S -> P : übernommen
  note left of P : sonst nach\n10 min\nRückfallkarte
end
S --> U : „Erinnerung“
U -> S : „In 1 Stunde“
S -> P : Antwort\n(ohne Modell)
S --> U : Bestätigung\nersetzt Karte
S -> I : „vom Server\nausgeführt“
I -> C : später:\nTo-dos\nnachziehen
@enduml
```

Einzelheiten: `pocket-remind.timer` ruft jede Minute `pocket-remind tick` auf; fällige Erinnerungen (z. B. r3 um 09:00) gehen als ein Auftrag mit `priority` dringend an den Concierge, der Zustand „zugestellt“ wird erst nach dem Auftrag gesetzt. Rückfallkarte und Karte des Concierge tragen denselben Schlüssel (`remind-r3`, per `pocket-card`), deshalb ist je Erinnerung nur eine Karte sichtbar; die Übernahme meldet pocket-server mit `pocket-remind ack r3`. Die Karte bietet „Erledigt / In 1 Stunde / Morgen“; die Auswahl (`remind:r3:1:1h`) führt pocket-server mit `pocket-remind answer` aus. Nach einem Ausfall holt der erste Lauf alles Fällige nach und markiert es als verspätet. Details: [`rollen.md`](../rollen.md#erinnerungen).

### Ablauf 8: Nächtliches Wartungsfenster

**Warum:** Claude Code soll aktuell bleiben, ohne laufende Arbeit abzubrechen. Deshalb gibt es feste Zeiten in der Nacht, eine Rolle wird nur neu gestartet, wenn sie gerade nichts tut, sie setzt danach ihre Sitzung fort, und der Nutzer kann alles verschieben ([Spec 001](../../specs/001-wartungsfenster/spec.md)).

```plantuml
@startuml
!include stil.puml
autonumber
hide footbox
participant "systemd-Timer" as T
participant "pocket-\nmaintenance" as M
participant "Claude Code" as C
participant "Rollen-\nSitzung" as R
T -> M : 03:00 nightly
M -> R : Auftrag „Nachtwartung“\nan den Concierge
T -> M : 04:30 run
alt Verschiebung aktiv
  M -> M : nur protokollieren
else normaler Plan
  M -> C : claude update
  M -> M : installierte mit laufender\nVersion je Rolle vergleichen
  loop veraltete Rollen, bis zu 6 Versuche
    alt Rolle arbeitet
      M -> M : 10 min warten
    else frei
      M -> R : Neustart, setzt\nmit continue fort
    end
  end
end
T -> M : 05:00 reboot
M -> M : Reboot nötig, keine\nVerschiebung, alle frei?
M -> M : Neustart des Servers
@enduml
```

Der Neustart einer Rolle ist `systemctl restart` (die Sitzung setzt mit `--continue` fort), der des Servers `systemctl reboot`. Details und Befehle: [`rollen.md`](../rollen.md#nächtliches-wartungsfenster).

## Zugang und Rechte

Die folgenden Abläufe zeigen das Zugangs- und Rechtekonzept aus [Kapitel 8](08-querschnittliche-konzepte.md#zugang-und-rechte), Stand 2026-12-01. Frühere Abläufe mit Web-Passwort, Passkey oder Step-up (über pocket-server oder, bis 2026-12-01, im Broker selbst) gibt es nicht mehr (ADR 47, 49, 50, 70).

### Ablauf 9: Anmeldung: Tailnet oder GitHub, dann Seitenrechte

**Warum:** Wer eine Anfrage schickt, entscheidet die Herkunft, und die kann nur `tailscaled` bezeugen. Im Tailnet reicht deshalb die Tailscale-Identität aus der Allowlist, ohne Web-Sitzung (ADR 45, 47). Von außen gibt es nur GitHub mit 2FA, und das Token wird sofort widerrufen, weil nur die Konto-ID gebraucht wird. Unabhängig davon fragt die Frontdoor vor jeder Seite bei pocket-server nach, ob genau dieses Konto genau diese Seite sehen darf.

```plantuml
@startuml
!include stil.puml
autonumber
hide footbox
actor "Browser" as B
participant "tailscaled" as T
participant "Frontdoor" as F
participant "pocket-server" as S
participant "GitHub" as G
B -> T : Seite öffnen
T -> T : Tailscale-\nKopfzeilen\nvon außen löschen
alt im Tailnet
  T -> F : + Identität
  F -> S : Prüfung,\nZone tailnet
  S -> S : Login in der\nAllowlist?
  S --> F : ok, ohne\nWeb-Sitzung
else über Funnel
  T -> F : + Funnel-\nKennung
  F -> S : Prüfung,\nZone public
  S --> F : nicht\nangemeldet
  F --> B : zur Anmeldung
  B -> S : mit GitHub anmelden
  S --> B : weiter zu GitHub (state, PKCE)
  B -> G : anmelden mit 2FA
  G --> B : zurück mit Code
  B -> S : Code
  S -> G : Code tauschen,\nKonto lesen,\nToken widerrufen
  S -> S : Konto in\nder Liste?\n2FA an?
  S --> B : Sitzung (7 Tage)
end
B -> F : jede Seite
F -> S : Prüfung für\ndiese Seite
S --> F : ok bzw. 403
F --> B : Seite bzw. 403
@enduml
```

**Im Tailnet** (früher Szenario T): Es gibt keine Web-Anmeldung. Der Browser ruft `https://<maschine>.<tailnet>.ts.net/concierge/` über WireGuard auf; `tailscaled` (serve :443) löscht `Tailscale-*` von außen und setzt `Tailscale-User-Login`. Die Frontdoor (Tailnet-Block :8080) fragt per `auth_request /auth/check` mit `X-PDC-Zone: tailnet`, `X-PDC-Site`, `X-Original-URI`, `X-Original-Method`; pocket-server (:8000) prüft Zone und `PDC_ALLOWED_LOGINS` und antwortet 204 (ohne Web-Sitzung) oder 403 für einen fremden Login. Die Web-UI bekommt ein CSRF-Token = HMAC(Schlüssel, Identität). `/broker/` geht nach derselben Prüfung (`X-PDC-Site: broker` → 204) an `web.sock`; der Broker prüft Zone und `PKB_ALLOWED_LOGINS`, nutzt seine Sitzung nur für CSRF und erlaubt alle Aktionen mit Akteur `tailnet:<login>`. Gezeigt mit getrennten Eingängen; beim gemeinsamen Eingang bestimmt der Verteiler die Zone aus denselben Kopfzeilen (Kapitel 8). Grenze: Ein lokaler Prozess kann dieselben Kopfzeilen über `127.0.0.1:8080` setzen (Kapitel 8, ADR 48).

**Öffentlicher Eingang, zu oder offen** (früher Szenario I, [Spec 008](../../specs/008-zugang-von-aussen/spec.md), [Spec 015](../../specs/015-frontdoor-github-login/spec.md) mit Nachtrag): Der Rechner hat kein Tailscale und kommt über Funnel (`https://<maschine>.<tailnet>.ts.net:8443/`). `tailscaled` setzt `X-Forwarded-For` und `Tailscale-Funnel-Request`, keine Identität; die Frontdoor (öffentlicher Block :8081) setzt `X-PDC-Zone: public` und entfernt `Tailscale-User-*`; pocket-server (öffentlicher Socket :8001) erkennt die Zone schon am Socket-Port und bedient nur Web-UI-Pfade.

| Anfrage von außen | Antwort |
| --- | --- |
| alles, solange keine gültigen GitHub-Werte da sind | 404, außer `/login` („nicht eingerichtet“), `/auth/methods`, Skript und Stil; `/auth/check` 401 |
| Anmeldeseite mit GitHub-Werten | „Mit GitHub anmelden“ |
| `POST /auth/login` (Passwort raten) | 410, es gibt kein Passwort mehr |
| `/inbox`, `/health`, `/internal/cards`, `/broker/`, `/auth/emergency`, auch mit gefälschten Tailscale-Kopfzeilen | 404 (Kopfzeilen gelöscht, Pfade gibt es öffentlich nicht; `/broker/` seit Spec 018 nur für den Eigentümer, Ablauf 10) |

**Anmeldung über GitHub-OAuth** (früher Szenario N, [Spec 015](../../specs/015-frontdoor-github-login/spec.md), [Spec 017](../../specs/017-web-konten/spec.md)): Gezeigt im Bild mit gemeinsamem Eingang auf 443 (Schalter, nur nach Probe-Anmeldung): `tailscaled` (Serve und Funnel) löscht `Tailscale-*` und setzt `Tailscale-Funnel-Request`, der Verteiler der Frontdoor leitet an `public.sock`; mit getrennten Eingängen läuft es gleich über `:8443` und den öffentlichen Block. Ablauf: `/auth/check` → 401, Frontdoor 302 auf `/login?next=/concierge/`; `GET /auth/github/start` speichert state, PKCE-Verifier und `next` (Cookie `__Host-pdc-oauth`, 10 min, einmal, an die Zone gebunden) und leitet zu `github.com/login/oauth/authorize` (`client_id`, `redirect_uri` aus `PDC_WEB_ORIGIN`, `read:user`, state, S256). Beim ersten Mal bestätigt der Nutzer „Authorize“. Im Rückruf `GET /auth/github/callback` prüft pocket-server state und Zone, tauscht den Code (`POST access_token` mit Client-Secret und Verifier), liest `GET /user` und widerruft das Token sofort (`DELETE /applications/{client_id}/token`). Erlaubt sind nur Konto-IDs aus der Kontenliste mit `two_factor_authentication = true`: dann Sitzung (SHA-256 in SQLite, Kennzeichen `github:<id>`, 7 Tage), Probe-Anmeldung vermerken, eine Seite der eigenen Herkunft leitet per 302 auf `next` (das Cookie `__Host-pdc-pub` kommt mit `SameSite=Strict` mit). Fremdes Konto oder ohne 2FA: Hinweis, keine Sitzung, Bremse je Quelle.

Notzugang ohne GitHub: `sudo pocket-web-login emergency` erzeugt einen Einmal-Link (10 Minuten, einmal), nur lokal über einen SSH-Tunnel auf pocket-server; die Sitzung gilt 12 Stunden. Über die Frontdoor ist `/auth/emergency` immer 404.

**Seite über die Frontdoor, mit Seitenrechten** (früher Szenario K, [Spec 011](../../specs/011-frontdoor/spec.md), [Spec 017](../../specs/017-web-konten/spec.md)): Eine Rolle hat ihre Web-App mit `base: "/app/"` gebaut und per `pocket-site add app --static …/dist` angemeldet. Ein Gast mit eigenem GitHub-Konto darf nur diese Seite öffnen.

| Gast fragt | Prüfung (`/auth/check`) | Ergebnis |
| --- | --- | --- |
| `GET /app/` (Cookie) | `X-PDC-Site: app`, `X-Original-URI: /app/`, `X-PDC-Zone: public`: Sitzung gültig? Konto noch in der Liste? „app“ für das Konto erlaubt (aus beiden Quellen)? → 204 | Frontdoor liest `index.html` (alias, keine Symlinks, keine Dotfiles), 200 mit `Cache-Control: no-store`, HSTS, `nosniff`, `frame-ancestors 'none'` |
| `GET /concierge/` | `X-PDC-Site: concierge` → 403 | 403, Seite für dieses Konto nicht freigegeben |
| `/internal/cards`, `/health`, `/inbox`, `/<nur-tailnet>/` | keine | 404 |
| `/broker/` bzw. `/<owner-only>/` | `X-PDC-Site-Zone: owner-only` → 403 | 403, nur Eigentümer |
| `GET /` (Startseite) | an pocket-server | nur erlaubte Seiten; `tailnet-only` grau „nur im Tailnet“ ohne Link; kein Broker |

Abmelden (`POST /auth/logout`) löscht die Sitzung: Jede weitere Prüfung ergibt 401, für alle Seiten. Lokale Dienste (`--upstream http://127.0.0.1:PORT`) laufen gleich, nur leitet die Frontdoor nach der Prüfung an den Dienst weiter, ohne die Sitzungs-Cookies, ungepuffert (SSE) und mit WebSocket-Upgrade; verändernde Anfragen nur aus derselben Herkunft.

**Weiteres GitHub-Konto zulassen** (früher Szenario U, [Spec 017](../../specs/017-web-konten/spec.md), gebaut: pocket-server liest die Kontenliste und prüft Seitenrechte; Abschnitt „Webseite: GitHub-Konten“ im Broker; `$pdc_site` in der Frontdoor):

1. Der Eigentümer löst im Broker (`/broker/`, Browser im Tailnet) den Login des Gasts auf; der Broker fragt `GET /users/<gast>` bei `api.github.com` (ohne Token, 10 s) und bekommt `id` und `login`.
2. Er fügt das Konto mit Seiten hinzu (z. B. `palast`); das Tailnet reicht, kein Step-up. Der Broker speichert `web_accounts`, protokolliert `webkonto-hinzugefügt` (`tailnet:<login>`) und schickt einen Hinweis an den Concierge.
3. Der Broker legt `github-accounts` (JSON) in die `outbox`; der Spool (root) schreibt `/etc/pocket-concierge/credentials/pocket-server/github-accounts` (0600).
4. pocket-server merkt die Änderung und liest neu, ohne Neustart. Der Gast meldet sich über GitHub an (oben), seine Konto-ID ist jetzt erlaubt, 2FA ist Pflicht.
5. Entfernt der Eigentümer das Konto später, schreibt der Broker eine neue Liste, und Sitzungen mit Kennzeichen `github:<id des Gasts>` sind sofort ungültig.

Eigentümer und letztes Konto lassen sich nicht entfernen; der Eigentümer lässt sich auf ein anderes Konto übertragen.

### Ablauf 10: Broker von außen: Eigentümer ändert direkt

**Warum:** Unterwegs ohne Tailscale soll der Eigentümer Anfragen freigeben können, ohne zweiten Durchlauf über GitHub. Die Frontdoor lässt nur seine GitHub-Sitzung durch; der Broker nimmt den Akteur aus seiner eigenen Kontenliste, nicht aus Kopfzeilen ([Spec 034](../../specs/034-broker-ohne-stepup/spec.md), ADR 70; früher Step-up nach ADR 52).

```plantuml
@startuml
!include stil.puml
autonumber
hide footbox
actor "Eigentümer\n(Internet)" as E
participant "Frontdoor" as F
participant "pocket-\nserver" as S
participant "Broker" as B
E -> F : Anfrage 7 freigeben
F -> S : Prüfung: nur Eigentümer,\ngleiche Herkunft
S --> F : ok
F -> B : Zone public,\nTailscale-Kopfzeilen leer
B -> B : Sitzung und CSRF?\nAkteur aus Kontenliste
B --> E : ok, protokolliert
@enduml
```

Der Eigentümer ist mit GitHub angemeldet (Ablauf 9). Einzelheiten:

1. `GET /broker/api/state` mit Cookie `__Host-pdc-pub`; die Frontdoor prüft mit `X-PDC-Site: broker`, `X-PDC-Site-Zone: owner-only` (204 nur für die Sitzung des Eigentümerkontos) und gibt mit `X-PDC-Zone: public` und leeren Tailscale-Kopfzeilen an den Broker. Antwort: Zustand, CSRF, Akteur `github:<login>`.
2. `POST requests/7/approve` mit `X-PKB-CSRF` und Broker-Sitzung: Die Frontdoor prüft wieder Eigentümer und Herkunft, der Broker Sitzung und CSRF-Token. 200, Protokoll `freigabe` mit `github:<login>` (Login des Eigentümers aus der eigenen Kontenliste, sonst `github:eigentuemer`).

Ein Gast bekommt schon an der Frontdoor 403. Gefälschte Kopfzeilen (`X-PDC-Zone`, `Tailscale-User-Login`, `X-PDC-Actor`) ändern weder Zone noch Akteur. Mit H1 antwortet der Broker auf Änderungen von außen 403 `tailnet_only`. Im Tailnet gilt Ablauf 11 mit `tailnet:<login>`.

### Ablauf 11: Geheimnis anfragen, freigeben, nutzen

**Warum:** Eine Rolle kann durch eingeschleuste Anweisungen verführt werden, und was in ihrer Ausgabe steht, steht im Verlauf. Deshalb bekommt sie den Wert nie: Sie bittet mit Zweck um Zugang, der Nutzer entscheidet, und der Broker führt den Request selbst mit eingesetztem Token aus und entfernt den Wert aus der Antwort ([Spec 005](../../specs/005-rechte-broker/spec.md)).

```plantuml
@startuml
!include stil.puml
autonumber
hide footbox
participant "Rolle" as R
participant "Broker" as B
participant "Concierge" as C
actor "Nutzer" as N
participant "OpenBao" as O
participant "Externer\nDienst" as X
R -> B : Zugang anfragen\n(Zweck, Dauer)
B -> B : Identität aus\ndem Socket,\nProtokoll
B --> R : Anfrage offen
B -> C : Hinweis ohne\nGeheimnis
C --> N : „Freigabe\nwartet“
N -> B : freigeben
R -> B : Request ohne Token
B -> B : Freigabe,\nMuster, Größe,\nRate?
B -> O : Wert lesen
B -> X : Request mit Token
X --> B : Antwort
B -> B : Wert entfernen,\nProtokoll\nohne Wert
B --> R : bereinigte Antwort
N -> B : später: entziehen
R -> B : Request
B --> R : abgelehnt (77)
@enduml
```

Einzelheiten zum Bild (früher Szenario O):

1. `pocket-secret request bilderrahmen --zweck "Tagesbild hochladen" --dauer 30d` über `role.sock`. Der Broker bestimmt die Identität `rolle:<rolle>` aus `SO_PEERCRED` und cgroup, lässt höchstens 10 offene Anfragen zu, protokolliert und antwortet „Anfrage #n offen“ (Exit-Code 0).
2. Über den Spool (`notify`) geht ein Hinweis ohne Geheimnis an den Concierge (`pocket-inbox --from broker`), der Zweck als Angabe der Rolle; der Concierge meldet „Freigabe wartet auf /broker/“.
3. Der Nutzer gibt auf `/broker/` frei (Rolle, Geheimnis, benutzen, z. B. 7 Tage); das Tailnet reicht. Der Broker speichert und protokolliert (`tailnet:<login>`).
4. `pocket-secret http bilderrahmen PUT /api/push/v1/frames/{frame_id}/image --data-file bild.png`: Der Broker prüft Freigabe, Sperre, Methode und Pfad im Muster, Größe und Rate, liest den Wert aus OpenBao (AppRole-Token, nur im Speicher) und schickt `PUT https://<dienst>/…` mit `Authorization: Bearer <wert>`, ohne Weiterleitungen zu folgen.
5. Aus der Antwort entfernt er Wert, Kodierungen und Token-Präfix und protokolliert Ziel und Ergebnis ohne Wert.
6. Nach Entziehen oder „Alles sperren“ lehnt der Broker ab (Exit-Code 77) und sendet nichts.

**Ersteinrichtung des Brokers** (früher Szenario R): Kein Henne-Ei mehr, das Tailnet reicht (ADR 47); GitHub-Werte sind nur für den öffentlichen Eingang nötig.

1. `sudo pocket-update` installiert OpenBao (mit Signatur- und Prüfsummenprüfung), Broker und Spool.
2. Der Nutzer öffnet `/broker/` im Tailnet (Login aus der Allowlist; Frontdoor → `web.sock`, `X-PDC-Zone: tailnet`) und sieht „Tresor nicht eingerichtet“.
3. „OpenBao initialisieren“ (POST, CSRF): Der Broker ruft `sys/init` (1 von 1) und `sys/unseal`, richtet mit dem Root-Token KV v2 `pocket/`, Audit-Gerät, AppRole und eine Policy nur auf `pocket/` ein und widerruft dann das Root-Token (`auth/token/revoke-self`).
4. Die AppRole geht über den Spool per `systemd-creds encrypt` nach `/etc/credstore.encrypted/`.
5. Der Unseal-Schlüssel wird genau einmal angezeigt (`no-store`); der Nutzer legt ihn in Passwortmanager und auf Papier ab und fügt ihn zur Kontrolle erneut ein (Vergleich nur im Browser).
6. Optional für den öffentlichen Zugang: Dienst-Zugang `github-oauth` eintragen (nächster Absatz), dann Probe-Anmeldung über `:8443`, auf Wunsch Schalter für 443.

**Dienst-Zugang für pocket-server** (früher Szenario S, GitHub-Anmeldung): Der Nutzer trägt im Broker (Tailnet) den Dienst-Zugang `github-oauth` ein (Client-ID, Client-Secret, Konto-ID des Eigentümers). Der Broker schreibt die Felder in OpenBao (KV v2), legt die Freigabe „ausliefern“ an `dienst:pocket-server` an (bis Widerruf), protokolliert und legt `outbox/pocket-server--github-oauth` (0600) ab. Der Spool schreibt `/etc/pocket-concierge/credentials/pocket-server/github-oauth` (0600, Dienstnutzer, nur Ziele aus `PKB_DELIVER_TARGETS`); pocket-server liest sie bei Änderung neu (`FileCredentialSource`, `PDC_GITHUB_CREDENTIAL_FILE`), und der öffentliche Eingang öffnet sich. Entziehen oder Löschen schreibt eine Entfernen-Marke; der Spool löscht die Datei, und der öffentliche Eingang ist wieder zu. Die Datei bleibt bei versiegeltem Tresor erhalten.

**Tresor nach Neustart entsperren** (früher Szenario P): OpenBao startet versiegelt, damit ein gestohlenes Laufwerk nichts verrät.

1. Der Broker fragt `GET sys/seal-status`, erhält `sealed` und schickt über den Spool einmal je Boot bzw. Episode den Hinweis „versiegelt seit …“ an den Concierge, der eine Karte „Broker entsperren“ zeigt.
2. Rollen bekommen bis dahin `sealed` (Exit-Code 75); mit `--wait` warten sie bis zu 30 Minuten.
3. Der Nutzer gibt auf `/broker/` (Tailnet reicht) den Unseal-Schlüssel aus dem Passwortmanager ein (POST, CSRF). Der Broker reicht ihn an `POST sys/unseal` durch, ohne ihn zu speichern oder zu protokollieren.
4. Richtiger Schlüssel: `sealed=false`, AppRole-Login (`role_id`, `secret_id` aus dem systemd-Credential), Token (1 h, nur im Speicher), Hinweis „Broker entsperrt“ an den Concierge. Nach 5 Fehlversuchen in 15 Minuten ist Entsperren 15 Minuten pausiert, mit Hinweis an den Concierge.

Am Terminal geht es auch: `sudo env BAO_ADDR=unix:///run/openbao/openbao.sock bao operator unseal`.

**Tool-Aufruf mit Bestätigung** (früher Szenario E), **Zielbild, nicht gebaut:** Der Broker ist heute kein MCP-Server; gebaut sind Anfragen, Freigaben und stellvertretende HTTP-Requests (oben). Später: Der Agent ruft z. B. `send_mail(...)` beim Broker auf; die Regel „nur nach Bestätigung“ erzeugt eine Ansicht „Mail an X senden?“ auf Dashboard, Playdate oder Brille; nach „Senden“ schickt der Broker die Mail mit gespeichertem Token, protokolliert und gibt das Ergebnis zurück. Bestätigung je Aufruf über Geräte-Karten ist ein späterer Schritt (Kapitel 12).

### Ablauf 12: GitHub über den Broker: Push mit Freigabe

**Warum:** Das Token soll nicht mehr bei den Agenten liegen, und Unumkehrbares soll nur mit dem Nutzer geschehen. Ein HTTP-Aufruf von `git` kann aber nicht stundenlang warten. Deshalb hält der Broker an, legt eine Anfrage an, die an genau diese Ref-Änderung gebunden ist, und führt denselben Push nach der Freigabe aus ([Spec 022](../../specs/022-github-ueber-broker/spec.md), ADR 58).

```plantuml
@startuml
!include stil.puml
autonumber
hide footbox
participant "Rolle\n(git)" as R
participant "Git-Gateway\n(Broker)" as G
participant "Concierge" as C
actor "Nutzer" as N
participant "github.com" as GH
R -> G : git push origin main\n(insteadOf, ohne Token)
G -> G : Rolle aus der cgroup,\nRepo in der Liste?
G -> GH : Spiegel holen (mit Token)
G -> G : Pack in Quarantäne:\nFast-Forward?\nWorkflow-Pfade?
G -> G : Default-Branch, Regel\n„Freigabe“: Anfrage #N
G --> R : [remote rejected]\n(Freigabe nötig: #N)
G -> C : Hinweis mit Zweck
C --> N : Karte
N -> G : freigeben (/broker/)
R -> G : derselbe Push
G -> G : Bindung passt,\nFreigabe verbrauchen
G -> GH : receive-pack mit Token
GH --> G : ok
G --> R : ok
@enduml
```

Einzelheiten zum Bild:

1. Ein Push auf einen Feature-Branch (neu oder Fast-Forward, ohne neue Workflow-Dateien) ist frei und geht sofort weiter; ebenso `gh pr create`, Kommentare, Issues, Neustart und Abbruch von Läufen. `gh` spricht dabei über `http_unix_socket` mit `gh.sock`; der Broker verwirft dessen Platzhalter-Token und setzt das echte ein.
2. Merge (`gh pr merge`, REST oder GraphQL) bindet die Freigabe zusätzlich an den Kopf-Commit, den der Broker unmittelbar vorher abfragt; ein neuer Commit braucht eine neue Freigabe.
3. Ein Push mit mehreren Refs wird als Ganzes entschieden; das Protokoll hat einen Eintrag je Ref (alt und neu, 12 Zeichen).
4. Fremdes Repo, unbekannte Identität, Profil „nur lesen“ beim Schreiben: sofort abgelehnt, ohne Anfrage. Tresor versiegelt: sofort „versiegelt“, „Alles sperren“: 423.

**Umstellen und zurück:** Alle Rollen teilen ein Home und brauchen GitHub zum Arbeiten. Erst wenn der neue Weg mit eigener Konfiguration nachweislich geht, verschwindet das Token aus dem Home: (1) Der Nutzer trägt das PAT im Broker ein und bestätigt die Repo-Listen; (2) `pocket-github probe` prüft mit isolierter Konfiguration und vermerkt das Ergebnis; (3) `sudo pocket-github-mode broker` verlangt eine grüne Probe, sichert die alte Anmeldung (root, 0600), schreibt Platzhalter, Socket und `insteadOf` ins Home und prüft per Inventur, dass kein Token mehr dort liegt; (4) bei Problemen `sudo pocket-github-mode direkt` (Sicherung zurück, ohne neues Token); (5) neues PAT im Broker, altes bei GitHub widerrufen, `bestaetige-rotation` löscht die Sicherung. `pocket-update` stellt nichts davon um.

### Ablauf 13: Privilegierte Aktion und `pocket-update` unter H1

**Warum:** Mit Härtung H1 hat keine Rolle mehr allgemeines sudo, damit eine verführte Rolle nicht root wird. root-Arbeit läuft deshalb nur über einen Katalog: Der Helfer `pocket-privd` baut den Befehl selbst, bindet ihn an einen Hash, der Nutzer sieht ihn wörtlich und gibt frei, und ausgeführt wird nur genau das, ohne Shell ([Spec 016](../../specs/016-haertung-h1/spec.md), standardmäßig aus).

```plantuml
@startuml
!include stil.puml
autonumber
hide footbox
participant "Rolle\n(ohne sudo)" as R
participant "Broker" as B
participant "pocket-\nprivd (root)" as H
participant "Concierge" as C
actor "Nutzer" as N
R -> B : Aktion anfragen\n(Zweck, warten)
B -> H : Befehl bauen
H -> H : Katalog,\nParameter prüfen,\nBefehl, Hash
H --> B : Befehl,\nKlasse, Hash
alt Zeitspanne für Rolle und Hash
  B -> H : ausführen,\nohne Freigabe
else sonst
  B -> C : Hinweis
  C --> N : „Aktion\nwartet“
  N -> B : Befehl wörtlich prüfen, freigeben
  B -> H : ausführen\n(Hash)
end
H -> H : neu bauen,\nHash gleich?\nProgramme\nroot-eigen?
H -> H : ohne Shell,\neigene Unit,\nZeitlimit
H --> B : Exit-Code,\nAusgabe
B --> R : Ergebnis
@enduml
```

Einzelheiten (früher Szenario Q): Die Rolle ruft z. B. `pocket-priv request apt-install ripgrep --zweck "…" --wait 10m` über `role.sock` (Identität aus der cgroup). `pocket-privd` (Socket-Aktivierung) prüft Aktion und Parameter typisiert gegen den Katalog, baut `argv`, bildet die kanonische Form und deren SHA-256 und liefert `argv`, Klasse, Hash und Anzeige. Eine Zeitspanne ohne neue Freigabe gibt es nur für dieselbe Rolle, denselben Hash und die Klassen `dienst` und `lesen`; sonst geht ein Hinweis (Befehl, Rolle, Zweck als Daten) über den Spool an den Concierge, und der Nutzer sieht auf `/broker/` `argv` wörtlich, Klasse, Hash und Zweck und gibt einmalig oder für eine Zeitspanne frei (Tailnet reicht). Vor dem Ausführen baut `pocket-privd` neu, vergleicht den Hash und prüft, dass Programme und Units root gehören; ausgeführt wird per `systemd-run` (`execve` ohne Shell, feste Umgebung, `cwd=/`, Zeitlimit) als Unit `pocket-priv-*`. Die Ausgabe (≤ 64 KB, bereinigt) geht an den Broker; die Rolle bekommt das Ergebnis bei `--wait` bzw. über `pocket-priv status`, das Protokoll enthält keine Ausgabe. Jede Abweichung in Aktion oder Parametern ergibt einen anderen Hash und damit eine neue Anfrage. Pakete, Netz, Firewall, System, Update und `raw` gibt es nur einmalig.

`pocket-update` ist ein Sonderfall (früher Szenario Q2): Die Bau-Rolle darf es selbst anstoßen, aber nur Änderungen an Doku und Web-Oberfläche spielen ohne Freigabe ein. Alles, was Host oder Server-Code ändert, braucht die Freigabe des Nutzers, gebunden an genau einen Commit.

```plantuml
@startuml
!include stil.puml
autonumber
hide footbox
participant "Bau-Rolle" as R
participant "pocket-\nupdate (root)" as U
participant "Broker" as B
actor "Nutzer" as N
participant "pocket-\nprivd" as H
R -> U : sudo\npocket-update
U -> U : holen,\nUnterschied\nprüfen
alt nur Doku,\nSpecs, Web-UI
  U -> U : einspielen
else sonst
  U -> B : Freigabe für\ndiesen Commit
  B -> H : Commit prüfen,\nDiffstat, Hash
  N -> B : Commits lesen,\neinmalig freigeben
  B -> H : ausführen (Hash)
  H -> H : einspielen\nals eigene\nUnit
  U --> R : „läuft“ bzw.\n„NICHT eingespielt“
end
note over U, H
  Freigabe gilt nur für
  genau diesen Commit;
  anderer Stand, neue Anfrage.
end note
@enduml
```

Einzelheiten: `pocket-update` läuft als root über die sudo-Allowlist und arbeitet im root-eigenen Klon `/opt/pocket-concierge` (`git fetch`, Unterschied `HEAD..origin/main`). Liegen alle Änderungen in der Positivliste (`docs/`, `specs/`, `server/web/`, `README.md`), folgen `checkout --detach <neu>` und `setup-host.sh`. Sonst (z. B. `host/`, `server/*.py`) fragt es als Agent `pocket-priv request pocket-update <commit> --wait 15m`; `pocket-privd` prüft, dass der Commit auf `origin/main` liegt, und zeigt Commit-Liste, Diffstat, Pfade außerhalb der Positivliste und Hash. Nach der Freigabe (nur einmalig) startet es `systemd-run --no-block` mit `pocket-update --apply <commit>` als Unit `pocket-update-<commit>`, danach `setup-host.sh`. Abgelehnt, abgelaufen oder Broker nicht erreichbar: „NICHT eingespielt“. Die Admin-Kennung spielt ohne Freigabe ein.

### Ablauf 14: Sprache transkribieren über den Broker

**Warum:** Für Voxtral braucht es einen Key von Mistral. Er soll so liegen wie alle anderen Tokens: nur im Broker, mit Freigabe, Protokoll und Sperre. Deshalb baut pocket-server den Request selbst, aber ohne Key, und der Broker setzt ihn ein ([Spec 029](../../specs/029-transkription-broker/spec.md), ADR 67). Audio geht nur bei `PDC_STT=voxtral` an Mistral; ohne `PDC_VOXTRAL_ZUGANG` gilt der alte Weg mit `MISTRAL_API_KEY`.

```plantuml
@startuml
!include stil.puml
autonumber
hide footbox
participant "Gerät" as G
participant "pocket-\nserver" as S
participant "Broker" as B
participant "Mistral" as M
participant "Concierge" as C
G -> S : Aufnahme\n(Chunks, done)
S -> S : WAV und\nMultipart bauen\n(ohne Key)
S -> B : Request\nohne Key
B -> B : dienst:pocket-server,\nFreigabe, Bindung
B -> M : mit Key
M --> B : JSON mit Text
B --> S : bereinigte\nAntwort
S --> G : Karte „Verstanden“
alt keine Freigabe, versiegelt
  B --> S : 77 bzw. 75
  S -> B : einmal Anfrage
  S -> C : einmal Hinweis
  S --> G : Karte mit Grund
end
@enduml
```

Einzelheiten: `stt.transcribe_voxtral_broker` baut mit httpx den Body (`model`, `language`, `file` als WAV), schreibt ihn in eine temporäre Datei und ruft `pocket-secret http <zugang> POST /v1/audio/transcriptions --data-file … --header "Content-Type: multipart/form-data; boundary=…" -o …` auf. Der Unterprozess bleibt in der cgroup von `pocket-server.service`, daher die Identität `dienst:pocket-server`. Der Broker reicht Body und `Content-Type` unverändert durch (bis 20 MB, 60 s) und setzt `Authorization: Bearer <key>` aus OpenBao ein. Im Modus `queue` meldet pocket-server Text oder Fehler an die Eingangs-Queue (Ablauf 3), die bei vorübergehenden Fehlern nach 2 Minuten erneut transkribieren lässt; im Modus `inbox` geht der Text als Auftrag an den Concierge (Ablauf 2). Anfrage und Hinweise merkt sich pocket-server in `stt-broker.json` bis zum nächsten Erfolg.

## Architektur-Seite neu bauen (Spec 019, ohne Bild)

Jede Minute startet `pocket-architektur.timer` den Bau-Dienst. Er liest nur `HEAD` und Zweig jedes Repos (billig) und vergleicht einen Fingerabdruck mit dem letzten Bau. Nur wenn sich ein Commit, die Repo-Liste, der Generator oder die Werkzeugkette geändert hat, liest er die Markdown-Dateien aus Git, rendert neue Diagramme in einem einzigen Java-Aufruf (bekannte kommen aus dem Cache) und gleicht die Ausgabe Datei für Datei ab. `status.json` schreibt er bei jedem Lauf. Warum so: Die Seite ist immer höchstens eine Minute alt, kostet ohne Commit fast nichts und braucht weder Netz noch Claude (keine Quota).

