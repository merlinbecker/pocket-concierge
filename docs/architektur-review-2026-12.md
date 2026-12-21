# Architektur-Review Dezember 2026

> Stand: 2026-12-21, Repo-Stand nach Spec 062. Ein Blick von außen auf das, was in den letzten Monaten gebaut wurde: was es ist, wo es schief gewachsen ist, wie es von außen angreifbar ist und welche Werkzeuge helfen würden. Kein Spec, keine Änderung am Code. Was daraus folgt, entscheidet der Eigentümer und wird jeweils ein eigener Spec.
>
> Grundlage: [arc42](arc42/README.md), [Vision](vision.md), [Rollen](rollen.md), die Anleitungen und eine gezielte Prüfung des Codes (`server/`, `broker/`, `eingang/`, `karten/`, `host/`, `.github/workflows/`). Bewertet wird der Standardbetrieb: Härtungsstufe H0, Schalter auf ihren Standardwerten.

## Kurz gesagt

Pocket Concierge ist ein persönlicher Assistent, der auf einem einzigen Server rund um die Uhr läuft. Mehrere Claude-Code-Sitzungen („Rollen“) arbeiten dort wie kleine Mitarbeiter mit eigenem Postfach. Der Nutzer spricht mit ihnen über sehr einfache Geräte und bekommt eine Tageskarte zurück. Alles, was geheim ist, liegt bei einem eigenen Dienst, dem Rechte-Broker, und nicht bei den Rollen.

Die Architektur ist für ein Ein-Personen-Projekt bemerkenswert sauber: kleine Dienste mit je einem Zustand, Sockets mit Prüfung der Prozess-Identität, Spec und Test für fast jeden Baustein, Doku im selben Commit. Schief gewachsen ist vor allem dreierlei: **doppelte Wege**, die nach dem Umschalten nie zurückgebaut wurden, **kopierter Sicherheitscode** in vier Diensten und eine **Sicherheitsgrenze, die heute nur auf dem Papier steht**, weil die Rollen im Standard allgemeines root-Recht haben. Von außen ist die Angriffsfläche klein und gut gebaut; das größte Risiko kommt von innen, von einer verführten Rolle.

## 1. Was gebaut ist

### Warum es so aussieht

Drei Ideen tragen das ganze System:

1. **Der Client ist dumm, der Server denkt.** Geräte nehmen nur auf, puffern, laden hoch und setzen Kacheln (Tiles) aus einer gemeinsamen Tilemap. Neue Darstellungen kommen über die Karten-DSL, nie über ein Geräte-Update. Darum können so unterschiedliche Geräte wie Browser, Playdate, Rabbit R1 und ein E-Ink-Bilderrahmen dieselbe Tageskarte zeigen.
2. **Alles ist entkoppelt.** Upload, Transkription, Einordnung, Agent und Zustellung hängen über Warteschlangen und Dateien zusammen. Fällt ein Glied aus oder ist die Quota aufgebraucht, geht vorne nichts verloren.
3. **Geheimnisse und Rechte wohnen woanders.** Rollen kennen keine Schlüssel. Sie fragen den Broker, der unter eigener Kennung läuft, den Tresor (OpenBao) verwaltet und je Rolle und Zweck freigibt.

### Kontext

```plantuml
@startuml
!include C4_Context.puml
!include stil.puml
Person(n, "Nutzer", "eine Person, Eigentümer")
System_Ext(ger, "Geräte", "Browser, Playdate, R1, Bilderrahmen")
System_Ext(ts, "Tailscale", "Tailnet mit Identität, Funnel öffentlich")
System(pc, "Pocket Concierge", "ein Server, Rollen, Dienste, Broker")
System_Ext(anth, "Anthropic", "Claude-Abo der Rollen")
System_Ext(gh, "GitHub", "Anmeldung von außen, Repos")
System_Ext(dritte, "Dienste Dritter", "Transkription, MCP-Dienste, Rahmen-Feeder")
Rel_D(n, ger, "spricht, tippt, schaut")
Rel_D(ger, ts, "HTTPS")
Rel_D(ts, pc, "einziger Weg hinein")
Rel_D(pc, anth, "Rollen, Triage")
Rel_D(pc, gh, "OAuth, Git über den Broker")
Rel_D(pc, dritte, "nur über den Broker")
@enduml
```

Das Bild zeigt, warum es nur einen Eingang gibt: Der Server hat keinen offenen Port für Anwendungen, alles kommt über Tailscale. Aus dem eigenen Tailnet bringt jede Anfrage eine Identität mit; über Funnel aus dem Internet zählt nur die GitHub-Anmeldung des Eigentümers oder ein Geräteschlüssel.

### Container

```plantuml
@startuml
!include C4_Container.puml
!include stil.puml
Person(n, "Nutzer und Geräte")
System_Boundary(s, "Server") {
  Container(fd, "Frontdoor", "nginx", "prüft vor jeder Seite, Zonen")
  Container(ps, "pocket-server", "FastAPI", "Anmeldung, Upload, STT, Dateien")
  Container(eq, "Eingangs-Queue", "Python, SQLite", "ablegen, einordnen, Ausgang")
  Container(ro, "Rollen", "Claude Code in tmux", "Concierge, Bau-Rolle, weitere")
  Container(kv, "Kartenverteiler", "Python, SQLite", "Tageskarte, Raster, Geräte")
  Container(br, "Rechte-Broker", "eigene Kennung", "Freigaben, GitHub, MCP, Anmeldung")
  ContainerDb(ob, "Tresor", "OpenBao", "Geheimnisse")
  Container(ops, "Betrieb", "systemd, Bash", "Watcher, Quota, Wartung, Update")
}
Rel_D(n, fd, "über Tailscale")
Rel_D(fd, ps, "Prüfung, Web-UI")
Rel_D(ps, eq, "Eingabe")
Rel_D(eq, ro, "Themen-Batch")
Rel_D(ro, kv, "Karte")
Rel_U(kv, ps, "Raster je Gerät")
Rel_D(ro, br, "Socket mit Identität")
Rel_D(br, ob, "")
Rel_U(ops, ro, "weckt, startet neu")
@enduml
```

Das Bild zeigt die beiden Stränge aus [Kapitel 5](arc42/05-bausteinsicht.md): oben Eingaben und Karten, unten Rechte und Geheimnisse. Sie berühren sich nur an der Frontdoor und am Broker.

### Die Bausteine in einem Satz

| Baustein | Was er tut | Seit |
| --- | --- | --- |
| Frontdoor | eigene nginx-Instanz; erzeugt aus `host/lib/frontdoor.py`; fragt vor jeder Anfrage pocket-server; Zonen `public`, `owner-only`, `tailnet-only`; Tailnet- und öffentlicher Eingang getrennt oder als gemeinsamer Eingang | Spec 011, 015, 018 |
| Funnel | öffentlicher Eingang über Tailscale, nur die Frontdoor dahinter | Spec 008, 015 |
| pocket-server | Web-UI, GitHub-Anmeldung, Sitzungen, Upload und Transkription, Weiche zu Queue und Kartenverteiler, Ablage für Dateien, Datenpakete, R1-Creation | Spec 001 ff., 058 |
| Ablage für Dateien | Hoch- und Herunterladen für den Eigentümer, gestreamt, ohne Symlinks, nie überschreiben | Spec 058 |
| Eingangs-Queue | jede Eingabe sofort ablegen und quittieren, Einordnung mit kleinem Modell oder Regeln, Batches für den Concierge, Ausgang der Rollen (`pocket-ausgang`) | Spec 024, 052 |
| Kartenverteiler | Tageskarte prüfen, auffrischen, je Gerät rendern und zustellen; Kopplung per Gerätecode; Bild-Abruf des Rahmens | Spec 023, 039–045 |
| Tile-Raster und Tilemap | ein Renderer für alle Geräteprofile; Tilemap aus dem Pixel-Editor | Spec 042, 050 |
| Rechte-Broker | Freigaben je Rolle, stellvertretende HTTP-Anfragen, GitHub-Gateway, MCP-Gateway mit OAuth, Claude-Anmeldung (Token und volle Anmeldung), Spool an root | Spec 005, 022, 056, 059–062 |
| Tresor | OpenBao, nur lokaler Socket, eigene Kennung | Spec 005 |
| Rollen | je Rolle eine Claude-Code-Sitzung in tmux (`pocket-role@`, `pocket-run`), eigene Inbox, eigener Stand in Dateien, Remote Control als Notzugang | Spec 002, 061 |
| Betrieb | Watcher (weckt Rollen), Quota (Pause, Statistik), Erinnerungen, Nachtwartung, `pocket-update`, `pocket-status` | Spec 003, 009, 010 |
| Härtung H1 | gebaut, im Standard aus: Rollen ohne allgemeines sudo, root-Aktionen über einen Helfer mit Katalog | Spec 016 |

## 2. Was schief gewachsen ist

Nichts davon ist ein Notfall. Es sind die typischen Spuren von 62 Specs in wenigen Wochen: Jede Spec war für sich sauber, aber zwischen ihnen ist Pflege liegen geblieben.

### 2.1 Doppelte Wege, die bleiben

Das Muster „neuer Weg parallel, Umschalten durch den Nutzer, danach Rückbau“ ist richtig. Der Rückbau kommt aber selten. Heute laufen nebeneinander:

| Alter Weg | Neuer Weg | Hängt an |
| --- | --- | --- |
| Karten-JSON und alte Renderer in Browser, R1 und Playdate (`render.js`, `renderer.lua`, `server/picpak.py`) | Tile-Raster | Paket G aus Spec 042, offen |
| gemeinsames Geräte-Token `PDC_TOKEN`, Modus `parallel` | Geräteschlüssel je Gerät | Umschalten `PDC_KARTEN_MODE` |
| Upload-Dienst des Bilderrahmens (`pocket-frame-push`) | Bild-Abruf (Spec 039) | Umschalten `KARTEN_PICPAK` |
| GitHub-Token im Home der Rollen | GitHub über den Broker | Umschalten und Token-Erneuerung |
| `MISTRAL_API_KEY` in der Umgebung | Transkription über den Broker | Schalter `PDC_VOXTRAL_ZUGANG` |
| Inbox-Weg für Eingaben | Eingangs-Queue | Rückfall, bewusst |
| `pocket-web-password` | `pocket-web-login` | abgekündigt, Skript und Test leben weiter |

Jeder doppelte Weg hat eigene Tests und eigene Sonderfälle im Code. Das kostet bei jeder neuen Spec Aufmerksamkeit und macht den Code schwerer zu lesen, als er sein müsste. Die Spalte „Format“ im Kartenverteiler zeigt schon, welches Gerät noch das Altformat holt; damit lässt sich Paket G ohne Rätselraten angehen.

### 2.2 Kopierter Sicherheitscode

Drei kleine, aber sicherheitskritische Module liegen als Kopien in mehreren Diensten:

- `peer.py` (Wer ruft am Socket an?) in Broker, Kartenverteiler und Eingangs-Queue; die Kopie in der Queue ist schon abgewichen.
- `secrets_scan.py` (Geheimnisse in Eingaben maskieren) in Queue und Kartenverteiler, mit unterschiedlichen Mustern.
- `livesperre.py` (Tests nie gegen Live-Daten) in drei Diensten, noch gleich.

Dazu kommt die Zugangsprüfung selbst: Zone aus der Kopfzeile der Frontdoor lesen, Tailnet-Login prüfen, CSRF prüfen. Das ist in pocket-server, Broker, Kartenverteiler und Queue je eigens gebaut, mit drei verschiedenen CSRF-Verfahren und leicht unterschiedlicher Herkunftsprüfung. Jede einzelne ist vertretbar. Aber ein Fehler, der in einer Kopie behoben wird, bleibt in den anderen. Ein gemeinsames kleines Paket für diese vier Dinge würde das beenden.

### 2.3 Große Module

`server/main.py` hat über 2 200 Zeilen und enthält Zugang, Anmeldung, Upload, Jobs, Karten-Weiche, Dateien, Pakete und R1. `karten/pocket_karten/core.py` hat über 1 300. Das ist noch beherrschbar, aber jede Spec fügt dort etwas an. Ein Schnitt nach Themen (Router je Bereich) wäre mechanisch und mit den vorhandenen Tests gut abgesichert.

### 2.4 Doku, die nachhinkt

Die Doku ist insgesamt sehr gut gepflegt. Gefundene Abweichungen:

- `docs/rollen.md` und `docs/bootstrap.md` nennen `POCKET_CONCIERGE_ROLE_REPOS` als Quelle für Rollen-Repos. Das stimmt nur für den Weg über Pulumi: Die Variable wird dort in die Datei `/etc/pocket-concierge/role-repos` geschrieben, und nur diese Datei liest `host/setup-host.sh`. Wer ohne Pulumi einrichtet, muss die Datei anlegen; das steht nirgends.
- Der Kontext in [Kapitel 3](arc42/03-kontextabgrenzung.md) zeigt als Dienste mit Zugangsdaten nur GitHub, Transkription und Rahmen-Dienst; MCP-Dienste Dritter (Spec 059) und die Claude-Anmeldung über den Broker (Spec 061, 062) fehlen im Bild.
- Der arc42-Einstieg nennt als letzten Gesamtdurchgang den 01.12.; seitdem sind zehn Specs dazugekommen.
- „Kein offener Port“ gilt für Anwendungen. Der SSH-Dienst wird vom Repo nicht auf das Tailnet beschränkt; abgeschirmt wird er von der Firewall des Anbieters, die Pulumi anlegt. Wer ohne Pulumi oder bei einem anderen Anbieter einrichtet, hat diesen Schutz nicht automatisch.
- `CLAUDE.md` ist mit rund 70 sehr langen Zeilen zum zweiten Architekturdokument geworden. Sie ist präzise, aber für Menschen kaum noch lesbar und wird bei jeder Sitzung ganz geladen. Details gehören in Specs und Anleitungen, die sie heute schon verlinkt.

### 2.5 Fehler, die still bleiben

Robustheit ist ein Ziel des Projekts, und viele Stellen sollen bewusst weiterlaufen. Die Kehrseite: Wenn etwas dauerhaft scheitert, merkt es niemand.

- In `host/` stehen rund 100 `|| true` und rund 165 `2>/dev/null`, am meisten in `setup-host.sh`, `broker.sh`, `frontdoor.sh` und `githubmode.sh`. Ein Teil ist richtig (optionale Werkzeuge), ein Teil verschluckt echte Fehler bei der Einrichtung.
- Im Python-Code gibt es keine nackten `except:`, aber rund 55 `except Exception` und gut 35 Fänger, die nur `pass` enthalten.
- `ExecStartPre=-…pocket-mcp einrichten` in der Rollen-Unit und viele `EnvironmentFile=-…`: Fehlt eine Datei oder scheitert die Einrichtung, startet der Dienst trotzdem, ohne MCP bzw. ohne die erwartete Einstellung.

Vorschlag: keine Jagd auf alle Stellen, sondern eine Regel. Was still weiterlaufen darf, schreibt eine Zeile ins Journal; `pocket-status` zählt Warnungen der letzten 24 Stunden je Dienst. Dann fällt Dauerversagen auf, ohne dass die Robustheit leidet.

### 2.6 Tests und CI

Fast jeder Baustein hat Tests, auch die Bash-Werkzeuge, und die CI läuft je Bereich mit Pfadfiltern. Lücken:

- `aufbewahrung.py` und beide `secrets_scan.py` haben keinen eigenen Test.
- Die Pfadfilter passen nicht ganz: `host/tests` prüft auch Kartenverteiler und Queue (`test-karten.sh`, `test-eingang.sh`), der Host-Workflow startet aber bei Änderungen in `karten/` oder `eingang/` nicht.
- Abhängigkeiten sind offen angegeben (`fastapi>=0.115`, `httpx>=0.27` …) und werden bei jedem `pocket-update` neu aufgelöst. Ein schlechter Release wie der von `opentelemetry-api` im Dezember landet so ungeprüft auf dem Server. Es gibt keinen Lock und keine Meldung über bekannte Lücken.
- Actions sind im Playdate-Workflow auf Commits festgelegt, in allen anderen nur auf Tags.
- Playdate und R1 sind nie auf echter Hardware gelaufen (bekannt, [Kapitel 11](arc42/11-risiken.md)).

## 3. Sicherheit von außen

### Was aus dem Internet erreichbar ist

```plantuml
@startuml
!include C4_Container.puml
!include stil.puml
Person_Ext(x, "Jemand im Internet")
System_Boundary(s, "Server") {
  Container(fd, "Frontdoor, öffentlicher Eingang", "nginx", "Tailscale-Kopfzeilen gelöscht")
  Container(login, "Anmeldung", "pocket-server", "GitHub-OAuth, Sitzung Strict")
  Container(web, "Web-UI, Dateien, Seiten", "Zone public / owner-only", "nur mit Sitzung")
  Container(dev, "Geräte-API", "nur mit zwei Schaltern", "Geräteschlüssel, Bremse")
  Container(brk, "Broker, Karten", "owner-only", "Eigentümer darf alles, mit H1 nur lesen")
}
Rel_D(x, fd, "Funnel")
Rel_R(fd, dev, "Geräte")
Rel_D(fd, login, "erst anmelden")
Rel_D(login, web, "Sitzung")
Rel_D(web, brk, "nur Eigentümer")
@enduml
```

Das Bild zeigt, warum die Fläche klein ist: Ohne gültige GitHub-Sitzung des freigegebenen Kontos endet jede Anfrage an der Frontdoor bei der Anmeldung oder mit 404. Die Geräte-API ist nur nach zwei bewussten Schaltern offen, dann nur mit eigenem Geräteschlüssel und mit Bremse.

### Geprüft und für gut befunden

- **Identität kommt nur vom Tailscale-Dienst.** Der öffentliche Eingang löscht alle Tailscale-Kopfzeilen vor der Weitergabe; pocket-server entscheidet „öffentlich“ zusätzlich über den Socket, auf dem die Anfrage ankommt, und im Zweifel immer für „öffentlich“. Eine Stichprobe gegen den eigenen Server mit gefälschten Kopfzeilen bestätigte das (401 bzw. 404).
- **Sitzungen und CSRF.** Sitzungs-Cookies sind `Secure`, `HttpOnly`, `SameSite=Strict`; verändernde Anfragen brauchen ein Token und eine passende Herkunft (`Sec-Fetch-Site`, `Origin`).
- **Rücksprung nach der Anmeldung.** `safe_next` lässt nur eigene Pfade zu; die Zwischenseite aus Spec 060 gilt nur für den einen Rückrufpfad des Brokers und hängt am einmaligen `state` des OAuth-Ablaufs. Kein offener Redirect gefunden.
- **Ablage für Dateien.** Jeder Pfadteil wird geprüft, keine Symlinks, Schreiben mit `O_EXCL|O_NOFOLLOW`, nie überschreiben, Download nur als Anhang, `nosniff`. Traversal nicht möglich.
- **OAuth zu MCP-Diensten.** PKCE S256, `state` einmalig mit Ablauf, Tokens nur im Tresor.
- **Logs.** Das Zugriffsprotokoll der Frontdoor schreibt den Pfad ohne Query, also keine OAuth-Codes oder Schlüssel. Eingaben werden vor dem Speichern auf Token-Muster geprüft.
- **Spool an root.** root nimmt nur bekannte Dateinamen, prüft Größe und Typ, folgt keinen Symlinks und lässt die Datei der vollen Claude-Anmeldung unabhängig noch einmal prüfen.

### Bewertung der bekannten Risiken

Die Risiken aus [Kapitel 11](arc42/11-risiken.md) sind ehrlich beschrieben. Ihre Gewichtung aus Sicht dieses Reviews:

| Risiko (Kapitel 11) | Einschätzung |
| --- | --- |
| 1. Rollen mit allgemeinem root-Recht (H0) | **hoch.** Das ist die eigentliche Schwachstelle des Systems. Eine Rolle liest fremde Inhalte (Mails, Notizen, Webseiten, Issues); eine eingeschleuste Anweisung hätte root und damit alles: Tresor im entsperrten Zustand, alle Anmeldungen, alle Repos. Alle Kennungsgrenzen der Architektur wirken erst mit H1. |
| 2. Tailnet-Zone lokal nachahmbar | **hoch, aber nur zusammen mit 1 oder einem anderen lokalen Einbruch.** Betroffen ist nicht nur der lokale Tailnet-Eingang der Frontdoor: Auch die Web-Sockets von Broker, Kartenverteiler und Queue glauben ohne H1 den Zonen-Kopfzeilen jedes lokalen Prozesses. Der Umbau für H1 muss alle diese Stellen abdecken, nicht nur den Frontdoor-Port. |
| 3. GitHub-Token im Home | **mittel bis hoch.** Ein Token mit Schreibrecht auf öffentliche Repos ist das naheliegendste Ziel einer verführten Rolle. Die Umstellung auf den Broker ist gebaut und billig. |
| 4. Ein Faktor je Weg | **mittel.** Bewusste Entscheidung; vertretbar mit Hardware-Schlüssel bei GitHub. Ohne H1 bedeutet eine übernommene GitHub-Sitzung: Geheimnisse freigeben, Gerät koppeln, vertrauliche Karten lesen. |
| 8. Dienste unter der Agenten-Kennung | **mittel.** Folgt aus 1; mit H1 wird es das nächste Thema. |
| Volle Claude-Anmeldung in jedem Rollen-Home (Spec 062) | **mittel, neu in der Liste aufzunehmen.** Die Anmeldedatei liegt bei allen Rollen unter derselben Kennung; jede Rolle kann die Anmeldung jeder anderen lesen und mitnehmen. Das ist ohne eigene Kennungen je Rolle nicht lösbar, sollte aber in Kapitel 11 stehen. |

### Neu gefunden

Eine von außen ausnutzbare Lücke wurde nicht gefunden. Kleinere Punkte, alle ohne direkten Angriffsweg von außen:

- Der Root-Dienst, der den Spool des Brokers zustellt, läuft ohne systemd-Sandbox. Er ist sorgfältig geschrieben, aber er ist die einzige Stelle, an der root Daten einer anderen Kennung verarbeitet. Eine Sandbox mit den wenigen nötigen Schreibpfaden wäre billig.
- Mehrere Dienste unter der Agenten-Kennung (Rollen, Watcher, Quota, Erinnerungen) haben keine systemd-Schutzoptionen. Unter H0 ist das egal; mit H1 lohnt `NoNewPrivileges` und ein schreibgeschütztes System, wo es geht.
- Die Rückruf-Adresse für MCP-Dienste ergibt sich ohne `PKB_PUBLIC_URL` aus dem `Host` der Anfrage. Nur der Eigentümer erreicht die Seite, das Risiko ist klein; fest setzen ist trotzdem sauberer.
- Seiten der Rollen teilen sich die Herkunft mit Web-UI und Broker (bekannt). Die Frontdoor setzt `frame-ancestors`, aber keine weitere Content-Security-Policy. Eine strenge CSP für Web-UI, Broker und Kartenverteiler würde eine fehlerhafte Rollen-Seite deutlich entschärfen.

## 4. Werkzeuge für Qualität

Heute prüft die CI: pytest je Dienst, `shellcheck` für alle Host-Skripte, `node --check` und `node --test` für JavaScript, `visudo -c` für die sudoers der Härtung, `nginx -t` mit einem Integrationstest der Frontdoor, PlantUML für die Doku. Das ist für ein Ein-Personen-Projekt viel. Es fehlen: ein Python-Linter, eine Prüfung der Abhängigkeiten, ein Geheimnis-Scan und Sicherheitsregeln für den Code.

| Werkzeug | Nutzen hier | Aufwand und Lärm | Empfehlung |
| --- | --- | --- | --- |
| SonarQube / SonarCloud | Dashboard, Duplikate, Code Smells | eigener Dienst oder Konto, viel Lärm, deutsche Bezeichner irritieren Regeln, Quota für das Abarbeiten | **nein.** Für eine Person zu schwer; die Duplikate aus 2.2 sind bekannt. |
| ruff | Fehler, tote Importe, ungenutzte Variablen; mit den Regelgruppen `S` (bandit) und `BLE` auch unsichere Muster und breite Fänger | ein Schritt in der CI, Sekunden Laufzeit, anfangs einige Dutzend Treffer | **ja, jetzt.** Mit kleinem Regelsatz beginnen, bestehende Treffer einmal markieren. Ersetzt bandit. |
| bandit | Sicherheitsmuster in Python | doppelt zu ruff `S` | nein, über ruff |
| pip-audit | bekannte Lücken in Abhängigkeiten | ein Schritt, kaum Lärm | **ja, jetzt**, zusammen mit festen Versionen (Lock oder `constraints.txt`) |
| Dependabot | Updates für pip und GitHub Actions als PR | eine Datei, wöchentlich gebündelt wenig Lärm | **ja, jetzt**, gruppiert und wöchentlich |
| gitleaks | Geheimnisse im öffentlichen Repo | ein Schritt, gelegentlich Fehlalarm bei Testdaten | **ja, jetzt.** GitHubs eigenes Secret Scanning ergänzt es; private Namen prüft besser ein lokaler Hook mit einer Liste außerhalb des Repos. |
| shellcheck | schon in der CI | – | bleibt |
| CodeQL | Datenfluss-Analyse (Pfade, Injection) für Python und JavaScript, für öffentliche Repos frei | Standard-Setup per Klick, Läufe brauchen Minuten, mäßiger Lärm | **Q1**, als wöchentlicher Lauf, nicht bei jedem Push |
| semgrep | eigene Regeln, etwa „keine Zone aus Kopfzeilen ohne Socket-Prüfung“ | Regeln schreiben und pflegen | irgendwann, falls sich ein Muster wiederholt |

Kurz: Kein großes Werkzeug, sondern vier kleine Schritte in der bestehenden CI (ruff, pip-audit, gitleaks, Dependabot), zusammen etwa ein halber Tag. Das deckt den größten Teil dessen ab, was SonarQube hier bringen würde, ohne neuen Dienst und ohne Dauerlärm.

## 5. Empfehlungen

Aufwand: S bis ein halber Tag, M ein bis drei Tage, L mehr. Jede Zeile wäre ein eigener Spec.

### Jetzt

| # | Was | Aufwand | Nutzen |
| --- | --- | --- | --- |
| 1 | **Weg zu H1 freimachen und H1 einschalten:** Tailscale auf einen Unix-Socket der Frontdoor zeigen lassen; die Web-Sockets von Broker, Kartenverteiler und Queue nur noch für die Frontdoor öffnen (wie der Broker es mit H1 schon tut) | L | schließt Risiko 1 und 2; macht alle Kennungsgrenzen erst wirksam |
| 2 | **GitHub über den Broker umstellen** und das alte Token erneuern | S (Nutzer) | nimmt das naheliegendste Ziel aus dem Home der Rollen |
| 3 | **Kleine CI-Werkzeuge:** ruff mit `S` und `BLE`, pip-audit, gitleaks, Dependabot; Abhängigkeiten mit `constraints.txt` festhalten | S | Fehler und bekannte Lücken fallen vor dem Server auf |
| 4 | **Doku nachziehen:** Rollen-Repos (Datei statt Variable), Kontextbild mit MCP und Claude-Anmeldung, Risiko „Anmeldedatei in jedem Rollen-Home“ in Kapitel 11 | S | Doku stimmt wieder mit dem Code |

### Q1

| # | Was | Aufwand | Nutzen |
| --- | --- | --- | --- |
| 5 | **Gemeinsames Paket** für Socket-Identität, Live-Sperre, Geheimnis-Scan und Zonen-/CSRF-Prüfung | M | ein Sicherheitsfehler wird einmal behoben, nicht viermal |
| 6 | **Rückbau doppelter Wege:** Paket G aus Spec 042, gemeinsames Geräte-Token, Upload-Dienst des Rahmens, `pocket-web-password`, `MISTRAL_API_KEY`; je Weg erst umschalten, dann löschen | M | weniger Code, weniger Sonderfälle, schnellere Specs |
| 7 | **Stille Fehler sichtbar machen:** Regel „wer schluckt, schreibt ins Journal“, Warnungszähler in `pocket-status`; Sandbox für den Spool-Dienst | S–M | Dauerversagen fällt auf |
| 8 | **Eigene Kennung für pocket-server, Kartenverteiler und Queue** (Risiko 8) | L | Rollen können Sitzungen und vertrauliche Karten nicht mehr lesen |
| 9 | **CodeQL** wöchentlich; CSP für Web-UI, Broker und Kartenverteiler | S | zweite Meinung zum Datenfluss; Seiten der Rollen weniger gefährlich |

### Irgendwann

| # | Was | Aufwand | Nutzen |
| --- | --- | --- | --- |
| 10 | `server/main.py` und `karten/…/core.py` nach Themen schneiden | M | leichter zu lesen und zu ändern |
| 11 | `CLAUDE.md` auf Grundsätze und Verweise kürzen | S | weniger Kontext je Sitzung, lesbar für Menschen |
| 12 | SSH ausdrücklich nur im Tailnet lauschen lassen (nicht nur über die Firewall des Anbieters) | S | zweite Schicht, auch bei anderem Hosting |
| 13 | eigene Kennung je Rolle | L | Rollen können sich gegenseitig nicht mehr lesen, auch nicht die Anmeldungen |
| 14 | Playdate und R1 auf echter Hardware prüfen | S je Gerät (Nutzer) | erst dann ist der dünne Client wirklich erprobt |

## Was ausdrücklich gut ist

Damit das Bild nicht schief wird: Die Specs sind lückenlos, Entscheidungen haben ADRs, Schalter werden nie von einem Update umgelegt, Tests laufen nie gegen Live-Daten (und das wird erzwungen), Geheimnisse haben einen klaren Ort, und die Doku erklärt das Warum. Die Frontdoor mit vorgeschalteter Prüfung, die Socket-Identität per `SO_PEERCRED` und cgroup und der Spool statt direkter root-Rechte sind gute, einfache Lösungen für einen Server, den eine Person betreibt.
