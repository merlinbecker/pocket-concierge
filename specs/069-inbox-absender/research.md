# Research: Inbox mit bezeugtem Absender

Stand 2026-12-22. Am Server wurde nichts ausgeführt.

## 1. Verhindern oder bezeugen?

| | Broker stellt zu (nur er schreibt in Inboxen) | Broker bezeugt, `pocket-inbox` stellt zu |
| --- | --- | --- |
| Schutz unter einer Kennung | keiner: Inboxen bleiben für alle Rollen beschreibbar | Fälschung wird erkennbar |
| Rechte des Brokers | Schreiben in alle Homes (heute `ProtectHome=tmpfs`) | keine neuen |
| Broker aus | Aufträge gehen verloren oder brauchen einen zweiten Weg | Zustellung wie bisher, nur unbezeugt |
| Prüfen | – | offline mit dem öffentlichen Schlüssel |

**Entscheidung: bezeugen.** Verhindern geht erst mit eigenen Kennungen je Rolle; bis dahin wäre ein Zusteller nur Aufwand ohne Schutz und ein neuer Ausfallpunkt.

## 2. Unterschrift oder Register beim Broker?

Statt zu unterschreiben könnte der Broker die Prüfsumme jedes Auftrags in seiner Datenbank merken; Prüfen hieße dann „Broker fragen“. Das braucht keinen Schlüssel, aber der Broker muss beim Prüfen laufen, und die Datenbank wächst mit jedem Auftrag. Eine Unterschrift steht im Auftrag selbst, lässt sich jederzeit prüfen und hinterlässt beim Broker nichts. **HMAC scheidet aus**, weil jeder Prüfer den Schlüssel bräuchte und damit auch unterschreiben könnte. **Entscheidung: Ed25519** (kurz, schnell, deterministisch, keine Parameter).

## 3. Womit unterschreiben?

- `cryptography` (Apache-2.0 oder BSD-3-Clause, MIT-kompatibel): wäre neue Abhängigkeit im Broker mit Binär-Rad; im Prüfer (Shell) nicht direkt nutzbar.
- PyNaCl (Apache-2.0, MIT-kompatibel): dasselbe, dazu libsodium.
- **`openssl` 3** (Apache-2.0, Systempaket): kann Ed25519 mit `pkeyutl -sign/-verify -rawin` (Eingabe als Datei, nicht von stdin). Vorhanden auf Ubuntu; `setup-host.sh` installiert es sicherheitshalber. Broker (Unterschrift) und `pocket-inbox verify` (Prüfung) nutzen dasselbe Werkzeug, der Prüfer braucht kein Python.

**Entscheidung: `openssl` per Unterprozess.** Keine neue Python-Abhängigkeit, keine GPL. Kosten: ein Prozessstart je Auftrag (wenige Millisekunden). Der Broker-Dienst darf Programme starten (`SystemCallFilter=@system-service`), `PrivateTmp` gibt ihm einen eigenen Temp-Ordner für die Aussage.

## 4. Was wird unterschrieben?

Die fertige Auftragsdatei ohne die Zeile `attest:` (SHA-256), dazu Absender (vom Broker), Empfänger, Kennung und Zeit. Weil Kopf und Text in der Prüfsumme stecken, sind auch `from:`, `reply_to:`, `kind:` und `priority:` gebunden. Empfänger und Kennung stehen zusätzlich in der Aussage, damit der Prüfer sie ohne Parsen des Textes gegen Kopf und Ordner halten kann. Die Zeile `attest:` steht zuletzt im Kopf; der Prüfer entfernt genau sie (nur im Kopf) und rechnet nach. Eine feste Kennung `pocket-inbox-attest-v1` am Anfang trennt die Aussage von allem anderen, was der Schlüssel je unterschreiben könnte; Kennung und Empfänger sind auf Zeichen ohne Zeilenumbruch beschränkt, damit niemand eine zweite Zeile einschmuggelt.

## 5. Welche Absender gelten als bezeugt?

- `rolle:<name>`: Prozess in `system.slice/…/pocket-role@<name>.service`. Bezeugt, wenn `from:` gleich `<name>`.
- `dienst:<unit>`: anderer Dienst des Systemmanagers (pocket-server, Eingang, Nachtwartung, Quota, Watcher, Spool). In diese cgroups kommt ohne root niemand; Dienste sind Code aus dem Repo und dürfen den Absender wählen (Nachtwartung schreibt `concierge`).
- `nutzer:<uid>`, `admin`, `unbekannt:<uid>`: unterschrieben, aber nicht als Absender einer Rolle gewertet. Eine Sitzung am Terminal lässt sich unter der gemeinsamen Kennung nicht sicher von einer Rolle unterscheiden.

## 6. Ablehnen oder markieren?

Der Entwurf sah vor, ein abweichendes `--from` abzulehnen. Das schützt nicht (die Datei lässt sich direkt schreiben) und kann Aufträge verlieren, etwa wenn eine Rolle ein Werkzeug aufruft, das einen festen Absender setzt. **Entscheidung:** zustellen, warnen, beim Prüfen „abweichend“ melden.

## 7. Wohin mit dem Ergebnis?

Die Datei bleibt unverändert (sonst bräche die Unterschrift). Der Watcher prüft beim Wecken alle liegenden Aufträge und hängt bei unbezeugten einen Satz an die Weck-Nachricht. Die Schleifenbremse (Spec 068) zählt mit öffentlichem Schlüssel nur bezeugte Rollen als Absender; bezeugte Dienste bleiben frei, alles Unbezeugte bildet ein eigenes Paar `unbezeugt→<rolle>`, damit ein selbst eingetragenes `web` die Bremse nicht umgeht. Der Nutzer am Terminal fällt damit auch unter dieses Paar; zehn Weckvorgänge in 30 Minuten reichen dafür. Ohne Schlüssel bleibt die Bremse wie in Spec 068.

## 8. Schlüssel

Einmal von `setup-host.sh` (root) erzeugt: `openssl genpkey -algorithm ed25519`, Datei im Datenordner des Brokers mit 0600 und Kennung `pocket-broker`; der öffentliche Teil wird bei jedem Lauf daraus abgeleitet und nur bei Änderung ersetzt. Der Broker erzeugt nichts selbst (`ProtectSystem=strict`, `/etc` ist für ihn nur lesbar). Rotation: privaten Schlüssel löschen, `pocket-update`; alte Aufträge gelten danach als ungültig bezeugt. Nicht vorgesehen: mehrere gültige Schlüssel.

## 9. Grenze ohne H1

Rollen mit sudo können den privaten Schlüssel lesen. Bis H1 hilft die Bezeugung gegen Versehen und gegen eingeschleuste Anweisungen ohne root-Missbrauch; mit H1 ist sie belastbar.
