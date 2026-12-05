# 4. Lösungsstrategie

> Teil der [Architektur nach arc42](README.md). Stand: 2026-12-05.

Die Strategie lässt sich in einem Satz sagen: **Vorne nimmt eine Queue alles sofort an, in der Mitte arbeitet der Agent in seinem eigenen Takt, hinten verteilt ein eigener Dienst eine einzige Karte an dumme Geräte, und alles, was ein Geheimnis braucht, geht durch den Broker.** Die folgenden Abschnitte begründen die einzelnen Teile aus den Qualitätszielen.

```plantuml
@startuml
!include C4_Container.puml
!include stil.puml
Person(n, "Nutzer")
Container(g, "Dumme Geräte", "Web, Playdate, R1, Bilderrahmen", "zeichnen nur, puffern Eingaben")
Container(q, "Eingangs-Queue", "eigener Dienst", "nimmt alles an, quittiert sofort")
Container(c, "Concierge und Rollen", "Claude Code", "arbeiten in Batches, nur mit Quota")
Container(k, "Kartenverteiler", "eigener Dienst", "eine Tageskarte, je Gerät gerendert")
Container(b, "Rechte-Broker", "eigener Dienst", "Geheimnisse benutzen, nie zeigen")
Rel_D(n, g, "")
Rel_D(g, q, "Eingabe")
Rel_D(q, c, "Themen-Batch")
Rel_D(c, k, "Tageskarte")
Rel_U(k, g, "beim Melden des Geräts")
Rel_R(c, b, "Dienste, GitHub")
@enduml
```

## Ablegen geht immer: die Queue zuerst

Eine Eingabe darf nie darauf warten, dass ein Modell Zeit hat. Darum steht vor allem anderen eine eigene Eingangs-Queue. Sie speichert jede Eingabe sofort und schickt eine Quittung an das Gerät, von dem sie kam. Erst danach ordnet ein kleines, günstiges Modell die Eingabe einem Thema zu, und der Concierge holt sich Themen-Batches, wenn er Quota hat. Auf dem Weg dorthin gilt Store-and-forward: Jede Aufnahme hat eine eigene Kennung, wird in nummerierten Stücken hochgeladen, die sich gefahrlos wiederholen lassen, und wartet bis dahin im Ausgangspuffer des Geräts. Fällt das Netz weg, geht nichts verloren; kommt es wieder, setzt der Upload dort fort, wo er abbrach.

## Dumme Geräte, eine Karte

Die Geräte sind so verschieden, dass jede Logik auf dem Gerät mehrfach gebaut und mühsam aktualisiert werden müsste. Darum beschreibt der Agent seine Ausgaben geräteunabhängig als Karte nach einer festen Sprache (der Karten-DSL), und der Server prüft jede Karte, bevor sie ein Gerät sieht. Kaputte Ausgaben werden zur Textkarte, nie zum Absturz.

Seit dem 01.12. gibt es nur noch eine Karte, die Tageskarte „heute“. Abends wird sie zur Abschluss-Ansicht mit Erledigtem und Verschobenem; eine eigene Abendkarte gibt es nicht mehr. Antworten und Rückfragen liegen als Fenster über der Tageskarte. Das macht die Geräte ruhig und den Kartenverteiler einfach.

**Die Tilemap ist das einzige Darstellungsmittel.** Der Server rendert jede Karte je Geräteprofil zu einem Raster aus Tile-Nummern, die Geräte setzen nur noch Tiles. Auch das Bild für den Bilderrahmen entsteht aus diesem Raster. Damit gibt es nur noch einen Renderer statt drei, und kein Gerät zeichnet Schrift oder Formen an der gemeinsamen Tilemap vorbei. Gebaut sind Renderer, Auslieferung, Bilderrahmen, Playdate, Web und R1. Alte Geräte bekommen weiter das bisherige Format, bis der Nutzer es abschaltet ([Kapitel 8](08-querschnittliche-konzepte.md#tilemap-als-einziges-medium)).

## Der Agent wird nie von selbst tätig

Der Concierge arbeitet nie nach Uhrzeit oder aus eigenem Antrieb. Auslöser ist immer etwas von außen: eine Eingabe des Nutzers oder ein Gerät, das sich meldet. Meldet sich ein Gerät, prüft der Kartenverteiler die Tageskarte. Was er selbst ausrechnen kann – Tageszeit, vorbeigegangene Termine, ob „Gerade dran“ noch stimmt –, rechnet er ohne Modell aus. Nur was fehlt, bestellt er genau einmal beim Concierge. Der Bilderrahmen holt sein Bild dementsprechend selbst, wenn er aufwacht.

Der Gewinn: Im Leerlauf kostet der Assistent keine Quota, und die Karte stimmt immer dann, wenn jemand hinschaut.

## Kontrollierte Werkzeuge: Fähigkeit statt Geheimnis

Ein Agent mit Shell liest alles, was in seiner Reichweite liegt, und kann durch eingeschleuste Anweisungen verführt werden. Deshalb liegen Zugangsdaten nie bei den Rollen, sondern in einem Tresor hinter einem eigenen Dienst, dem Rechte-Broker. Rollen bitten den Broker, eine Anfrage stellvertretend auszuführen; er setzt den Schlüssel ein, prüft das Ziel, protokolliert und verweigert, wenn keine Freigabe besteht. Für GitHub geht das noch weiter: Die gewohnten Werkzeuge der Rolle enden im Broker, der jeden Aufruf einer Regel zuordnet und Unumkehrbares nur nach Freigabe durch den Nutzer erlaubt.

## Sicherer Zugang ohne eigenes Passwort

Wer anfragt, bezeugt der Tailscale-Dienst (Tailnet) oder GitHub mit Zwei-Faktor-Anmeldung (von außen). Eine eigene Frontdoor prüft vor jeder Seite und jedem Asset, ob die Anfrage durch darf. Der Eigentümer darf von beiden Seiten alles; Gäste sehen nur ihre Seiten. Die Härtung H1 nimmt den Rollen später das allgemeine root-Recht und beschränkt den Eigentümer von außen wieder auf Ansehen und Mindern.

## Getrennte Dienste statt eines großen

Jeder Dienst hält genau einen Zustand und eine Verantwortung: Anmeldung und Gerätezugang, Eingangs-Queue, Kartenverteiler, Broker, Tresor. Sie reden über lokale Sockets, an denen der Empfänger die Identität des Absenders prüft. So lässt sich jeder Dienst einzeln abschalten, einzeln härten und einzeln ersetzen.

## Sicher umschalten

Alles mit Außenwirkung wird gebaut, aber standardmäßig ausgelassen. Umschalten darf nur der Nutzer, nach einer Probe und mit einem dokumentierten Rückweg. Ein Update stellt nie etwas um. So können neue Wege parallel zum alten laufen, bis sie sich bewährt haben.

## Im Rahmen der Quota

Der Assistent arbeitet ereignisgesteuert und kostet im Leerlauf nichts. Läuft eine Rolle ins Limit, pausiert alles bis zur echten Reset-Zeit und wird danach in sinnvoller Reihenfolge geweckt. Erinnerungen und Antworten auf Erinnerungskarten laufen ohne Modell, damit sie auch in der Pause pünktlich sind.

## Eine Ablage für Dateien

Große Dateien kommen über die Web-Oberfläche auf den Server und Ergebnisse über dieselbe Seite zurück. Dazwischen liegt nur ein Verzeichnis, das alle Rollen kennen; es braucht weder einen neuen Dienst noch einen fremden Speicher. Die Ablage ist so angelegt, dass später weitere Geräte oder ein selbst betriebener Abgleichdienst andocken können: feste Unterordner für Eingang und Ergebnisse, freie Unterordner darunter und Pfade, die sich nicht ändern.

## Nachvollziehbare Architektur

Jedes Feature entsteht über Spec Kit als Spec mit Plan, und jede Umsetzung zieht diese Architektur im selben Zug nach. Eine Seite auf dem Server zeigt Specs und arc42 aller Bau-Repos aus dem committeten Stand.
