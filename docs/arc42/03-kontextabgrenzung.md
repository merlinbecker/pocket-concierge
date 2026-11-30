# 3. Kontextabgrenzung

> Teil der [Architektur nach arc42](README.md).

Das Bild zeigt, warum es nur zwei Wege hinein gibt: Geräte und Browser kommen immer über Tailscale (Tailnet mit Identität oder öffentlich über Funnel mit GitHub-Anmeldung), und alles, was ein Geheimnis braucht, geht nach außen nur über den Broker.

```plantuml
@startuml
!include C4_Context.puml
!include stil.puml
Person(user, "Nutzer", "lädt Ideen ab, liest das Lagebild")
System_Ext(ts, "Tailscale", "Tailnet mit Identität; Funnel als öffentlicher Eingang")
System_Ext(mentra, "MentraOS", "Brille G1")
System(pc, "Pocket Concierge", "Always-on-Agent auf Claude Code, eigener Server")
System_Ext(anthropic, "Anthropic", "Claude-Modelle")
System_Ext(stt, "Transkription", "lokal oder Voxtral")
System_Ext(dienste, "Kalender, Mail, To-do, GitHub", "Dienste mit Geheimnis")
System_Ext(gh, "GitHub-Anmeldung", "einziger Login von außen")
Rel(user, ts, "Sprache, Text, Auswahl")
Rel(ts, pc, "Identität oder Zone öffentlich")
Rel(mentra, pc, "Sprache, Tasten")
Rel(pc, anthropic, "Modell")
Rel(pc, stt, "Audio, optional")
Rel(pc, dienste, "nur über den Broker")
Rel(pc, gh, "OAuth")
Lay_D(anthropic, dienste)
Lay_D(stt, gh)
@enduml
```

| Nachbar | Richtung | Inhalt |
| --- | --- | --- |
| Geräte | ↔ | Eingaben (Audio, Text, Auswahl) hin, Ansichten zurück |
| Anthropic | ↔ | Prompts und Antworten von Claude Code (Rollen mit dem Abo); seit Spec 024 auch die Triage der Eingangs-Queue (`claude -p` mit Haiku, ohne Werkzeuge) |
| Transkription | ↔ | Audio hin, Text zurück; lokal oder Voxtral |
| Kalender, Mail, To-do, GitHub | ↔ | Nur über den Rechte- und Tool-Broker |
| GitHub (Repos, API, Git) | ↔ | Nach der Umstellung nur über den Broker ([Spec 022](../../specs/022-github-ueber-broker/spec.md), ADR 58): `gh` über `gh.sock`, `git` über das Git-Gateway auf `127.0.0.1`; das PAT liegt nur im Broker, Kritisches braucht eine Freigabe. Bis der Nutzer mit `pocket-github-mode broker` umstellt, arbeiten die Rollen direkt mit dem PAT (ADR 22) |
| Externe Dienste mit Geheimnis (zuerst der Bilderrahmen-Dienst) | → | Nur über den Rechte-Broker: Er setzt das Token ein und schickt den Request an das freigegebene Ziel; Rollen sehen kein Token ([Spec 005](../../specs/005-rechte-broker/spec.md), gebaut). Uploads auf den Rahmen machen Dienste mit eigener Identität (`pocket-frame-push` bzw. der PicPak-Adapter des Kartenverteilers), beide standardmäßig aus bzw. im Schatten |
| OpenBao (lokal) | ↔ | Tresor für Geheimniswerte auf demselben Server, nur Unix-Socket, nur für den Broker; Binärdatei von GitHub-Releases (Signatur und Prüfsumme geprüft) |
| MentraOS | → | Miniapp auf dem Handy leitet Brillen-Eingaben weiter und zeigt Ansichten an (**nicht gebaut**; braucht eine öffentliche Geräte-API, die es bewusst noch nicht gibt, Kapitel 13) |
| Tailscale Funnel | → | Öffentlicher Eingang für Browser ohne Tailscale; erreicht nur den öffentlichen Eingang der Frontdoor (Anmeldung, Web-UI, öffentliche Seiten), Anmeldung nur über GitHub, ohne GitHub-Werte zu ([Spec 008](../../specs/008-zugang-von-aussen/spec.md), [Spec 011](../../specs/011-frontdoor/spec.md)) |
| Tailscale | ↔ | Tailnet mit Identität der Geräte; `tailscale serve` setzt `Tailscale-User-Login`. Im Tailnet reicht diese Identität aus der Allowlist für alles, auch für `/broker/` (ADR 45, 47); von außen ist `/broker/` nur für den Eigentümer mit GitHub-Step-up (ADR 52) |
| GitHub (Anmeldung) | ↔ | Einzige Anmeldung aus dem Internet: Browser wird zu GitHub geleitet, pocket-server tauscht den Code gegen ein Token, liest `GET /user` und widerruft das Token sofort ([Spec 015](../../specs/015-frontdoor-github-login/spec.md)). Der Broker löst beim Zulassen weiterer Konten Logins über `api.github.com/users/<login>` zur Konto-ID auf, ohne Token ([Spec 017](../../specs/017-web-konten/spec.md)) |
| Webseiten von Rollen | ← | Rollen bzw. Projekte stellen statische Seiten (Build-Ordner) oder lokale Dienste bereit; der Browser erreicht sie nur über die Frontdoor unter `/<name>/` mit dem gemeinsamen Zugang ([Spec 011](../../specs/011-frontdoor/spec.md)) |
