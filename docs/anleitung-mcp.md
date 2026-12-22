# Anleitung: MCP-Dienste Dritter über den Broker (Spec 059)

Manche Dienste bieten einen eigenen MCP-Server an (Model Context Protocol), über den ein Agent ihre Daten lesen kann, z. B. Aufnahmen und Transkripte eines Diktiergeräts. Pocket Concierge verbindet solche Dienste **selbst**: Die Anmeldung beim Dienst und die Tokens liegen nur im Rechte-Broker (OpenBao). Rollen sehen nur die Werkzeuge, die du ihnen freigibst, und rufen sie über den Befehl `pocket-mcp` auf. Der Broker prüft bei jedem Aufruf Rolle und Werkzeug, setzt das Token ein und schreibt ins Protokoll.

Vorlage im Repo: **Plaud** (`https://mcp.plaud.ai/mcp`, Lese-Werkzeuge `list_files`, `get_file`, `get_note`, `get_transcript`, `get_current_user`). Andere Dienste gehen genauso, wenn sie OAuth mit dynamischer Registrierung und PKCE anbieten.

## Was du brauchst

- Den Broker mit entsperrtem Tresor ([Anleitung Broker](anleitung-broker.md)).
- Ein Konto beim Dienst.
- Den Stand mit Spec 059 auf dem Server (`sudo pocket-update`).

## Schnellweg: offene Anfrage aus der Konfiguration

So musst du auf der Seite nur noch „Verbinden“ klicken.

1. In `/etc/pocket-concierge/pocket-concierge.env` eintragen, welche Rollen welchen Dienst bekommen (Platzhalter durch die Namen deiner Rollen ersetzen):

   ```bash
   POCKET_CONCIERGE_MCP_VORSCHLAG="plaud:<rolle-a>,<rolle-b>:lesen"
   ```

   Format je Eintrag: `<dienst>:<rolle>[,<rolle>…][:lesen]`, mehrere Einträge durch `;`. `lesen` heißt: die Lese-Werkzeuge der Vorlage (Vorgabe). Statt `lesen` geht auch eine Liste wie `list_files+get_transcript`. `login` und `logout` lassen sich nie freigeben.
2. `sudo pocket-update`. Der Broker startet neu, legt den Dienst aus der Vorlage an und eine **offene Anfrage „Plaud verbinden“**. Der Concierge bekommt einen Hinweis und schickt dir eine Karte.
3. `/broker/` öffnen. Unter **Anfragen** (Zahl oben rechts in der Kopfleiste) steht die Anfrage mit den vorbereiteten Freigaben. Wer nichts bekommen soll: Haken weg. Dauer wählen (Vorgabe „bis Widerruf“).
4. **Verbinden** klicken, beim Dienst anmelden und zustimmen. Der Browser kommt zur Broker-Seite zurück: „MCP-Dienst verbunden“, darunter „verbunden als …“, der Ablauf des Tokens und die Werkzeuge.
5. Fertig. Die Rollen mit Freigabe werden neu gestartet, sobald sie gerade nichts tun (wie bei der Nachtwartung); beim Start trägt `pocket-mcp einrichten` den Dienst in ihre `.mcp.json` ein und schaltet ihn für Claude Code frei.

Gleiche Konfiguration, zweites `pocket-update`: nichts passiert doppelt. Ist der Dienst schon verbunden, entsteht keine Anfrage. Lehnst du die Anfrage ab, kommt sie mit derselben Zeile nicht wieder.

## Von Hand verbinden

1. `/broker/` → **MCP-Dienste** → „MCP-Dienst verbinden“, Vorlage wählen (oder Name und Server-URL frei eintragen).
2. „Anlegen und beim Dienst anmelden“, anmelden, zustimmen.
3. Unter **Freigaben**: Rolle (`rolle:<name>`), Dienst, Werkzeuge (Knopf „Vorbelegung ‚nur lesen‘“), Dauer, „Freigeben“. Die Rolle startet danach neu, sobald sie frei ist.

## Rückleitung klappt nicht?

Der Broker meldet sich beim Dienst mit der Rückruf-Adresse `https://<Adresse dieser Seite>/broker/oauth/rueckruf` an. Lehnt ein Dienst sie ab, gibt es eine Notlösung unter „Rückleitung klappt nicht?“: „Anmelde-Link erzeugen“ öffnet die Anmeldung mit einer Rückruf-Adresse auf localhost. Nach der Anmeldung zeigt der Browser eine Fehlerseite; die ganze Adresse aus der Adresszeile in das Feld kopieren und „Code übernehmen“. Eine feste Adresse für den Normalweg lässt sich mit `PKB_PUBLIC_URL` setzen (nur nötig, wenn der Host der Anfrage nicht stimmt).

## Im Alltag

- **Zustand:** `/broker/`, Menü **MCP-Dienste**, Warnungen auch in der **Übersicht**, und `pocket-status` (Zeile `MCP:`).
- **Token-Pflege:** Der Broker erneuert das Token selbst vor Ablauf und wenn der Dienst es ablehnt. Scheitert das (Freigabe beim Dienst widerrufen, Passwort geändert), steht dort **„neu verbinden nötig“**, `pocket-status` meldet es, und der Concierge bekommt einen Hinweis. Dann auf „Neu verbinden“ klicken und anmelden; Freigaben bleiben.
- **Trennen:** widerruft beim Dienst und löscht die Tokens; die Freigaben bleiben, liefern aber Fehler, bis du neu verbindest. **Löschen** (bei den Geheimnissen) entfernt Dienst und Freigaben.
- **Protokoll:** je Werkzeugaufruf Rolle, Dienst, Werkzeug, gekürzte Argumente, Größe der Antwort, Dauer und Ergebnis; nie Inhalte, nie Tokens. Aufbewahrung 90 Tage (`PKB_AUDIT_DAYS`).
- **Grenzen:** Antworten höchstens 20 MB (`PKB_MCP_MAX_MB`), 120 s je Aufruf (`PKB_MCP_TIMEOUT`).

## Für Rollen

```bash
pocket-mcp liste                  # eigene MCP-Dienste und erlaubte Werkzeuge
pocket-mcp einrichten             # .mcp.json abgleichen (läuft beim Start der Rolle von selbst)
```

In `.mcp.json` stehen nur Einträge der Form `{"command": "pocket-mcp", "args": ["<dienst>"]}`, kein Geheimnis. Eigene Einträge ohne Freigabe verschwinden, fremde Einträge bleiben unangetastet. In `.claude/settings.local.json` stehen die eigenen Namen unter `enabledMcpjsonServers`, damit Claude Code sie ohne Rückfrage startet. Gesperrt sind `login`, `logout`, alle nicht freigegebenen Werkzeuge sowie Ressourcen und Prompts; Aufrufe darauf ergeben einen Fehler, beim Dienst kommen sie nie an.

## Ehrlich

- Die Daten gehen weiter über den Dienst selbst (bei Plaud über Server in den USA), egal welcher Client fragt.
- Ohne Härtung H1 haben Rollen sudo. Der Broker schützt vor Versehen und eingeschleusten Anweisungen, nicht vor einer Rolle mit root-Rechten; das gilt für alle Geheimnisse im Broker.
