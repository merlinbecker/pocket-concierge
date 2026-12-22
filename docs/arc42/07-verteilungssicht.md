# 7. Verteilungssicht

> Teil der [Architektur nach arc42](README.md). Stand: 2026-12-22.

## Ein Server, getrennt durch Kennungen

Alles läuft auf einem einzigen Linux-Server, der nach außen nur Tailscale braucht (Abschnitt „Netzgrenze“). Getrennt wird nicht über Container oder virtuelle Netze, sondern über Unix-Kennungen, lokale Sockets mit Prüfung der Prozess-Identität und die Schutzfunktionen von systemd. Das ist für einen Server, den eine Person betreibt, einfacher zu verstehen und zu warten als ein Container-Verbund, und jede Grenze, auf die es wirklich ankommt, ist eine eigene Kennung.

```plantuml
@startuml
!include C4_Deployment.puml
!include stil.puml
Deployment_Node(srv, "Server", "Ubuntu, kein offener Port") {
  Deployment_Node(kr, "root") {
    Container(ts, "Tailscale-Dienst", "", "einziger Weg hinein")
    Container(pv, "root-Helfer", "", "nur mit H1")
  }
  Deployment_Node(ka, "Agenten-Kennung") {
    Container(dienste, "Frontdoor, pocket-server, Queue, Kartenverteiler", "", "")
    Container(ro, "Rollen", "Claude Code", "")
  }
  Deployment_Node(kb, "Broker-Kennung") {
    Container(br, "Rechte-Broker", "", "")
  }
  Deployment_Node(ko, "Tresor-Kennung") {
    ContainerDb(ob, "OpenBao", "", "nur lokaler Socket")
  }
}
Rel_D(ts, dienste, "")
Rel_D(ro, br, "Socket mit Identität")
Rel_D(br, ob, "")
Rel_U(br, pv, "")
@enduml
```

Das Bild zeigt, wo die Schutzgrenzen liegen. Alles, was die Rollen erreichen können, läuft unter der Agenten-Kennung: die Rollen selbst, aber heute auch Frontdoor, pocket-server, Eingangs-Queue und Kartenverteiler. Der Broker und der Tresor haben je eine eigene Kennung und sind nur über Sockets erreichbar, an denen der Empfänger nachprüft, wer anfragt. root bleibt dem Tailscale-Dienst und, mit H1, einem kleinen Helfer mit festem Katalog vorbehalten.

Die **Ablage für Dateien** (Spec 058) ist ein Verzeichnis außerhalb der Homes. Es gehört der Agenten-Kennung, weil Rollen und pocket-server heute (H0 und H1) unter ihr laufen, und trägt die Gruppe `pocket-dateien` mit setgid: Neue Dateien erben die Gruppe, und eine spätere eigene Kennung für pocket-server oder ein weiterer Dienst bekommt nur diese Gruppe, nicht mehr.

Daraus folgt eine bekannte Schwäche: Solange die Rollen allgemeines root-Recht haben (Stufe H0, heute), schützt keine Kennung wirklich vor einer verführten Rolle. Die Härtung H1 behebt das, setzt aber voraus, dass die Tailnet-Zone lokal nicht mehr nachgeahmt werden kann ([Kapitel 11](11-risiken.md)); dafür gibt es seit Spec 065 die Tailnet-Tür (Schalter, Standard aus).

## Zwei Wege hinein

Von außen kommt nur der Tailscale-Dienst herein. Er nimmt Anfragen aus dem Tailnet und, wenn der Nutzer das erlaubt, über Funnel aus dem Internet an und reicht sie an die Frontdoor weiter. Für das Tailnet setzt er die Identität des Absenders in die Anfrage; für Funnel markiert er sie als öffentlich. Diese Angaben kann eine Anfrage von außen nicht fälschen, weil der Tailscale-Dienst sie vorher löscht und selbst setzt. Von innen konnte das bisher jeder Prozess, weil der Tailscale-Dienst die Frontdoor über einen lokalen TCP-Port erreicht. Mit der Tailnet-Tür (Spec 065) liefert er an einen Unix-Socket, den nur Frontdoor und Tailscale-Dienst öffnen, und die Frontdoor erreicht pocket-server und die übrigen Dienste ebenfalls über Sockets, an denen der Empfänger die Frontdoor erkennt. Der öffentliche Eingang bleibt ein lokaler Port: Dort gilt nie eine Tailnet-Identität.

```plantuml
@startuml
!include C4_Deployment.puml
!include stil.puml
Person(bt, "Browser im Tailnet")
Person(bi, "Browser, Geräte im Internet")
Deployment_Node(srv, "Server") {
  Container(ts, "Tailscale-Dienst", "", "Identität oder Kennung öffentlich")
  Container(fd, "Frontdoor", "", "zwei Eingänge, Prüfung vor jeder Seite")
  Container(ps, "pocket-server", "", "Anmeldung, Geräte")
}
Rel_D(bt, ts, "Tailnet")
Rel_D(bi, ts, "Funnel")
Rel_D(ts, fd, "")
Rel_D(fd, ps, "")
@enduml
```

Das Bild zeigt, warum es zwei Eingänge gibt, obwohl der Eigentümer auf beiden dasselbe darf: Die Frontdoor muss wissen, ob sie eine Identität aus dem Tailnet erwarten kann oder eine GitHub-Sitzung verlangen muss. Gäste und Geräte kommen nur über den öffentlichen Eingang. Ein gemeinsamer Eingang auf dem Standardport ist gebaut, aber erst nach einer erfolgreichen Probe-Anmeldung einschaltbar.

## Netzgrenze

Von außen braucht der Server nur Tailscale: Tailnet und Funnel kommen über Verbindungen an, die der Tailscale-Dienst selbst aufbaut, nicht über offene Ports der öffentlichen Schnittstelle. Trotzdem lauscht auf einer frischen VM sshd öffentlich. Die Netzgrenze (Spec 064) schließt das: Die Host-Firewall lässt eingehend nur die Tailnet-Schnittstelle und den direkten UDP-Port von Tailscale zu, sshd verbietet Root-Login und Passwörter. So hängt der Zugang an einer einzigen, gut geprüften Tür statt an zwei, und eine versehentlich hinterlegte Schlüsseldatei öffnet nichts nach außen.

Der Preis ist ein Aussperr-Risiko: Fällt Tailscale aus, bleibt nur die Rettungskonsole des Hosters. Deshalb ist die Netzgrenze standardmäßig aus, wird mit einem Totmannschalter eingeschaltet (ohne Bestätigung aus einer zweiten Sitzung nimmt ein Timer sie zurück) und hat einen Rückweg aus einer Sicherung. Für neue Server ist sie über einen Schalter empfohlen. Schritte: [Anleitung](../anleitung-netzgrenze.md).

## Geräte und ihre Software

Die Geräte-Software wird unterschiedlich verteilt. Die Web-Oberfläche und die Creation für den Rabbit R1 liefert der Server selbst aus; eine neue Fassung ist nach dem Neuladen da. Die App für den Playdate baut die CI bei jeder Änderung und legt sie als Archiv ab, das der Nutzer über die Webseite von Panic auf sein Gerät lädt (Sideload). Weil das Repo öffentlich ist, enthält das Archiv weder Serveradresse noch Schlüssel; beides fragt die App beim ersten Start ab bzw. holt sie sich über die Kopplung per Gerätecode. Der Bilderrahmen braucht keine eigene Software von uns, nur den PikPakFeeder als Vermittler.

Seit Spec 049 enthält das Playdate-Archiv einen C-Teil mit libopus 1.5.2. Die CI lädt den Quelltext je Lauf, prüft die Prüfsumme und baut für das Gerät und für einen Linux-Prüfstand, der eine synthetische Sprachprobe kodiert und dekodiert. Auf dem Host ist dafür `libopus0` dazugekommen; `setup-host.sh` installiert es mit `sudo pocket-update`. Seit Spec 053 kommt der Kern der Playdate-App (Lua-Module und C-Teil) als Git-Submodul `playdate/kern` aus dem öffentlichen Repo playdate-kern; die CI checkt ihn mit aus, und ein neuer Stand wirkt erst, wenn ein Commit das Submodul anhebt.

```plantuml
@startuml
!include C4_Deployment.puml
!include stil.puml
Deployment_Node(ci, "GitHub Actions", "öffentlich") {
  Container(build, "Playdate-Build", "", "ohne Adresse, ohne Schlüssel")
}
Deployment_Node(pd, "Playdate") {
  Container(app, "App", "", "Adresse und Schlüssel nur am Gerät")
}
Deployment_Node(srv, "Server") {
  Container(kv, "Kartenverteiler", "", "Kopplung, Geräteschlüssel")
}
Rel_D(build, app, "Sideload durch den Nutzer")
Rel_D(app, kv, "koppeln, abrufen")
@enduml
```

## Updates und Wartung

Der Server wird nach dem Anlegen nie neu gebaut. Neue Fassungen aus dem Repo spielt ein Update-Befehl ein; die Bau-Rolle darf das selbst tun. Ein Update stellt dabei nie einen Schalter um: Was standardmäßig aus ist, bleibt aus, bis der Nutzer es umstellt. Nachts aktualisiert die Wartung Claude Code und das System und startet bei Bedarf neu. Als Notzugang, unabhängig von Frontdoor und pocket-server, bleibt die Fernsteuerung von Claude Code.

Seit Spec 059 ruft jede Rolle beim Start `pocket-mcp einrichten` auf (`ExecStartPre`, Fehler verhindern den Start nicht), und das Update gleicht die `.mcp.json` aller Rollen mit den Freigaben im Broker ab. Für neu freigegebene MCP-Dienste legt der Broker eine Marke in seinen Spool; root startet daraufhin eine kurzlebige Unit, die die Rolle wie die Nachtwartung nur im Leerlauf neu startet.

Welche Schalter es gibt, was sie bewirken und wer sie umlegt, steht als Tabelle im [Anhang](15-anhang.md#a-schalter-und-standardwerte).
