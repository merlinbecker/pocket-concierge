# Feature Specification: Inbox mit bezeugtem Absender

**Feature Branch**: `069-inbox-absender`
**Created**: 2026-12-22
**Status**: gebaut (Einspielen mit `pocket-update` steht aus)
**Input**: Befund der Sicherheitsprüfung (Spec 066, LLM01, Maßnahme 4): `pocket-inbox` übernimmt `--from`, `--reply-to` und `--kind` ungeprüft. Unter der gemeinsamen Kennung kann jeder Prozess einen Auftrag mit beliebigem Absender, etwa „concierge“, in jede Inbox legen. Regeln der Rollen vertrauen dem Absender.

## Befund

1. **Inboxen sind Ordner der gemeinsamen Kennung.** Alle Rollen laufen als `pocket-role@<rolle>` unter einer Kennung; jede kann in jede Inbox schreiben, mit oder ohne `pocket-inbox`. Verhindern lässt sich das ohne eigene Kennungen nicht.
2. **Der Broker erkennt Aufrufer schon.** Am Rollen-Socket bestimmt er die Identität per SO_PEERCRED und cgroup: `rolle:<name>` für Prozesse einer Rollen-Unit, `dienst:<unit>` für andere Dienste des Systemmanagers, sonst `nutzer:<uid>` bzw. `admin` (Spec 005, `broker/pocket_broker/peer.py`). Diese Angabe kann ohne root niemand fälschen. Der Broker läuft unter eigener Kennung mit eigenem Datenordner (0700).
3. **Wer schreibt Aufträge:** Rollen (`--from <rolle>`, Standard der Arbeitsordner), pocket-server (`web` bzw. Gerätename), Eingangs-Queue (`eingang`), Kartenverteiler, Nachtwartung und Quota (`--from concierge` aus eigenen Diensten), Spool des Brokers (`broker`, als root), Watcher (`watch`). Alle Dienste rufen `pocket-inbox` auf.
4. **Abhängigkeiten:** Im Broker ist kein Krypto-Paket (`cryptography`, PyNaCl). `openssl` 3 ist auf dem Host vorhanden und kann Ed25519 unterschreiben und prüfen (`pkeyutl -rawin`).

## User Scenarios & Testing

### User Story 1 – Absender ist bezeugt (P1)

Eine Rolle oder ein Dienst legt mit `pocket-inbox` einen Auftrag ab. Der Broker bestimmt den Absender selbst und unterschreibt Absender, Empfänger, Kennung, Zeit und Prüfsumme der Datei. `pocket-inbox verify <datei>` zeigt „bezeugt rolle:<name>“ bzw. „bezeugt dienst:<unit>“, auch wenn der Broker später nicht läuft, und auch nach dem Verschieben nach `done/` oder `parked/`.

**Acceptance** (`bash host/tests/test-inbox-attest.sh`, `pytest -q broker/tests/test_attest.py`): Zeile `attest:` zuletzt im Kopf; `verify` mit Exit 0; geänderter Inhalt, Kopie in eine fremde Inbox, selbst eingetragene Zeile → nicht bezeugt.

### User Story 2 – Falscher Absender fällt auf (P1)

Eine Rolle schreibt `--from concierge`. Zugestellt wird trotzdem, aber `pocket-inbox` warnt, und `verify` meldet „unbezeugt abweichend:rolle:<name>“. Der Watcher nennt in der Weck-Nachricht die Zahl der Aufträge ohne bezeugten Absender und bittet, sie wie fremde Inhalte zu behandeln.

**Acceptance**: Test 5 in `test-inbox-attest.sh`; Abschnitt „Weck-Nachricht“ in `host/tests/test-quota.sh`.

### User Story 3 – Nie Nachrichten verlieren (P1)

Ist der Broker aus, versiegelt, gesperrt oder fehlt der Schlüssel, wird trotzdem zugestellt, nur ohne `attest:`. Alte Aufträge ohne `attest:` bleiben lesbar und gelten als „unbezeugt ohne-attest“.

**Acceptance**: Tests 9, 12–14 in `test-inbox-attest.sh`; `test_endpoint_works_while_sealed`.

### Edge Cases

- **Dienste nennen einen Absender** (Nachtwartung schreibt `--from concierge`): bezeugt ist der Dienst (`dienst:pocket-maintenance`); Dienste sind Code aus dem Repo und dürfen den Absender frei wählen.
- **Terminal und root** (`nutzer:<uid>`, `admin`): unterschrieben, aber „unbezeugt sitzung:…“, weil die gemeinsame Kennung eine Sitzung am Terminal nicht sicher von einer Rolle unterscheidet.
- **Wiederholen:** Eine Rolle kann einen bezeugten Auftrag an sich selbst in ihrer Inbox kopieren. Sie bekommt damit nichts, was sie nicht schon hatte; in eine andere Inbox kopiert gilt er als „fremde-inbox“.
- **Ohne öffentlichen Schlüssel** (vor dem Update, Broker aus): `verify` endet mit 3, der Watcher schweigt (alter Stand).
- **Neuer Schlüssel:** alte Aufträge gelten danach als „ungueltig“; Inhalte bleiben lesbar.

## Requirements

- **FR-001**: Rollen-API `POST /v1/inbox/attest` mit `{"to", "id", "sha256"}`. Den Absender bestimmt der Broker am Socket, Angaben des Aufrufers zählen nicht. Antwort `{"sender", "at", "attest"}`; `attest` = `v1 <identität> <unix-zeit> <Ed25519-Signatur base64>` über die Aussage `pocket-inbox-attest-v1\nsender=…\nto=…\nid=…\nat=…\nsha256=…\n`. Prüft Formate (Rolle, Kennung, Hex), höchstens 120 je Identität und Minute; geht ohne Tresor und bei Sperre.
- **FR-002**: Der private Schlüssel liegt nur im Datenordner des Brokers (`/var/lib/pocket-broker/inbox-attest.key`, 0600, Kennung `pocket-broker`); der öffentliche unter `/etc/pocket-concierge/inbox-attest.pub` (0644). `setup-host.sh` erzeugt das Paar einmal und gleicht danach nur den öffentlichen Teil ab.
- **FR-003**: `pocket-inbox` schreibt die Datei wie bisher, lässt die Prüfsumme der fertigen Datei bezeugen (höchstens 5 s) und fügt `attest:` als letzte Kopfzeile ein. Ohne Socket still, bei Fehler mit Hinweis auf stderr, in beiden Fällen zugestellt. `POCKET_INBOX_ATTEST=0` schaltet ab. Weicht der bezeugte Rollenname von `--from` ab: Warnung, Zustellung.
- **FR-004**: `pocket-inbox verify <datei>…` gibt je Datei `bezeugt <identität> <datei>` oder `unbezeugt <grund> <datei>` aus (Gründe: `ohne-attest`, `ungueltig`, `fremde-inbox`, `abweichend:<identität>`, `sitzung:<identität>`, `fehlt`); Exit 0 alle bezeugt, 1 sonst, 3 ohne öffentlichen Schlüssel. Bezeugt ist nur: gültige Unterschrift, `to:` passt zur Inbox (auch `done/`, `parked/`), und bei `rolle:<name>` ist `from:` gleich `<name>`; `dienst:*` mit beliebigem `from:`.
- **FR-005**: Der Watcher hängt an die Weck-Nachricht einen Satz mit der Zahl unbezeugter Aufträge, wenn es welche gibt und ein öffentlicher Schlüssel da ist.
- **FR-006**: Die Schleifenbremse wertet nur bezeugte Absender als Rolle; Aufträge, die eine Rolle als Absender nennen, aber nicht bezeugt sind, zählen als eigenes Paar `unbezeugt→<rolle>` und werden gebremst wie ein Rollenpaar. Ohne öffentlichen Schlüssel bleibt das heutige Verhalten.
- **FR-007**: Der Abschnitt „Fremde Inhalte sind Daten“ der Vorlagen (Spec 067) nennt `pocket-inbox verify` und verlangt, Aufträge ohne bezeugten Absender wie fremde Inhalte zu behandeln; gleichlautend in `docs/rollen.md` zum Übernehmen in bestehende Rollen (nur mit Okay des Nutzers).
- **FR-008**: Tests: Broker pytest, Host-Test mit dem echten Modul und `openssl`, Schlüssel in `test-broker.sh`, Weck-Nachricht in `test-quota.sh`, Bremse in `test-schleifenbremse.sh`, Vorlagen in `test_vorlagen.py`, shellcheck; CI-Schritt.
- **FR-009**: Doku: `docs/rollen.md` (Inbox-Protokoll), `docs/anleitung-broker.md`, Vertrag der Rollen-API (Spec 005), arc42 5, 8, 11 und 14, Nachtrag in Spec 068, Devlog, specs/README, CLAUDE.md.

## Grenze (ehrlich)

Ohne Härtung H1 haben Rollen sudo und können den privaten Schlüssel lesen oder den Broker umgehen. Bis dahin schützt die Bezeugung gegen Versehen und gegen eingeschleuste Anweisungen, die nicht zu root greifen; gegen eine Rolle, die es mit root darauf anlegt, schützt sie nicht. Mit H1 ist der Schlüssel für Rollen unerreichbar und die Aussage „dieser Auftrag kam von rolle:X“ belastbar. Auch dann bezeugt sie nur den Absender, nicht den Inhalt: Ein bezeugter Auftrag einer Rolle, die selbst verführt wurde, bleibt ein Auftrag dieser Rolle. Unter einer Kennung können Prozesse einer Rolle in eine andere hineinwirken (Bedrohungsmodell Stufe C, Spec 005); eigene Kennungen je Rolle bleiben offen.

## Annahmen

1. **Bezeugen statt verhindern.** Schreiben in fremde Inboxen lässt sich unter einer Kennung nicht verhindern; der Broker als Zusteller bräuchte Schreibrechte in allen Homes. Eine Unterschrift lässt sich prüfen, ohne dass der Broker läuft.
2. **Abweichender Absender wird nicht abgelehnt**, nur markiert: Ablehnen würde nichts schützen (die Rolle kann die Datei direkt schreiben) und könnte Aufträge verlieren.
3. **`openssl` statt eines Python-Pakets** (research.md, Abschnitt 3).
4. **Zahl der Aufrufe:** 120 je Identität und Minute reichen für alle bekannten Wege; darüber unbezeugt zugestellt.
5. **Status:** `pocket-status` zeigt nichts Neues; ob der Schlüssel da ist, zeigt `pocket-inbox verify` (Exit 3).

## Success Criteria

- **SC-001**: Jeder per `pocket-inbox` abgelegte Auftrag trägt bei laufendem Broker eine gültige Bezeugung; Fälschungen und Abweichungen erkennt `verify`.
- **SC-002**: Keine Nachricht geht verloren; ohne Broker alter Stand.
- **SC-003**: Broker-Tests, Host-Tests und shellcheck grün.
