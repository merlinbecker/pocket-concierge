# 3. Kontextabgrenzung

> Teil der [Architektur nach arc42](README.md).

```mermaid
C4Context
    title Systemkontext Pocket Concierge

    Person(user, "Nutzer", "Lädt Ideen und Aufgaben ab, liest Lagebild, wählt nächste Schritte")

    System(pc, "Pocket Concierge", "Persönlicher Always-on-Agent auf Basis von Claude Code")

    System_Ext(anthropic, "Anthropic", "Claude-Modelle über das Abo des Nutzers")
    System_Ext(stt, "Transkription", "Lokal mit Whisper oder Voxtral-API")
    System_Ext(pim, "Kalender und Mail", "z. B. Google, Microsoft")
    System_Ext(todo, "To-do- und Notizdienst", "beliebig, per MCP")
    System_Ext(git, "GitHub", "Kleine private Code-Projekte")
    System_Ext(mentra, "MentraOS", "Plattform für Smart Glasses wie die G1")
    System_Ext(funnel, "Tailscale Funnel", "Öffentlicher HTTPS-Eingang zur Frontdoor")
    System_Ext(ts, "Tailscale", "Tailnet, Identität der Geräte, Serve")

    Rel(user, pc, "Sprache, Text, Auswahl", "Dashboard, Playdate, E-Ink, Brille")
    Rel(pc, anthropic, "Modellaufrufe", "HTTPS")
    Rel(pc, stt, "Audio", "optional extern")
    Rel(pc, pim, "Termine, Mails", "über den Broker")
    Rel(pc, todo, "Aufgaben, Notizen", "über den Broker")
    Rel(pc, git, "Issues, Commits, PRs", "über den Broker")
    Rel(mentra, pc, "Sprache und Tasten von der Brille", "Miniapp")
    Rel(user, funnel, "Web-UI und Webseiten vom Rechner ohne Tailscale", "HTTPS, GitHub-Anmeldung")
    Rel(funnel, pc, "nur öffentliche Seiten der Frontdoor", "TLS endet auf dem Server")
    Rel(user, ts, "alle Seiten und /broker/", "WireGuard, Tailscale-Login")

    UpdateLayoutConfig($c4ShapeInRow="3", $c4BoundaryInRow="1")
```

| Nachbar | Richtung | Inhalt |
| --- | --- | --- |
| Geräte | ↔ | Eingaben (Audio, Text, Auswahl) hin, Ansichten zurück |
| Anthropic | ↔ | Prompts und Antworten von Claude Code |
| Transkription | ↔ | Audio hin, Text zurück; lokal oder Voxtral |
| Kalender, Mail, To-do, GitHub | ↔ | Nur über den Rechte- und Tool-Broker |
| Externe Dienste mit Geheimnis (zuerst der Bilderrahmen-Dienst) | → | Nur über den Rechte-Broker: Er setzt das Token ein und schickt den Request an das freigegebene Ziel; Rollen sehen kein Token ([Spec 005](../../specs/005-rechte-broker/spec.md), MVP gebaut) |
| OpenBao (lokal) | ↔ | Tresor für Geheimniswerte auf demselben Server, nur Unix-Socket, nur für den Broker; Binärdatei von GitHub-Releases (Signatur und Prüfsumme geprüft) |
| MentraOS | → | Miniapp auf dem Handy leitet Brillen-Eingaben weiter und zeigt Ansichten an |
| Tailscale Funnel | → | Öffentlicher Eingang für Browser ohne Tailscale; erreicht nur den öffentlichen Eingang der Frontdoor (Anmeldung, Web-UI, öffentliche Seiten), Anmeldung nur über GitHub, ohne GitHub-Werte zu ([Spec 008](../../specs/008-zugang-von-aussen/spec.md), [Spec 011](../../specs/011-frontdoor/spec.md)) |
| Tailscale | ↔ | Tailnet mit Identität der Geräte; `tailscale serve` setzt `Tailscale-User-Login`. Im Tailnet reicht diese Identität aus der Allowlist für alles, auch für `/broker/` (ADR 45, 47); von außen ist `/broker/` nur für den Eigentümer mit GitHub-Step-up (ADR 52) |
| GitHub (Anmeldung) | ↔ | Einzige Anmeldung aus dem Internet: Browser wird zu GitHub geleitet, pocket-server tauscht den Code gegen ein Token, liest `GET /user` und widerruft das Token sofort ([Spec 015](../../specs/015-frontdoor-github-login/spec.md)). Der Broker löst beim Zulassen weiterer Konten Logins über `api.github.com/users/<login>` zur Konto-ID auf, ohne Token ([Spec 017](../../specs/017-web-konten/spec.md)) |
| Webseiten von Rollen | ← | Rollen bzw. Projekte stellen statische Seiten (Build-Ordner) oder lokale Dienste bereit; der Browser erreicht sie nur über die Frontdoor unter `/<name>/` mit dem gemeinsamen Zugang ([Spec 011](../../specs/011-frontdoor/spec.md)) |
