# Tasks: Inbox mit bezeugtem Absender

- [x] T001 Befund: Wege zu `pocket-inbox` (Rollen, Dienste, Spool), Identität am Rollen-Socket, Abhängigkeiten im Broker, `openssl` mit Ed25519
- [x] T002 Spec, Research, Plan, Tasks mit Annahmen und Grenze ohne H1
- [x] T003 Broker: `attest.py` (Aussage, Unterschrift mit `openssl`, Formate, Rate), `POST /v1/inbox/attest`, Schlüsselpfad; `broker/tests/test_attest.py`
- [x] T004 Host: Schlüsselpaar in `setup_broker` (`broker_attest_key`), `openssl` in der Paketliste; `test-broker.sh`
- [x] T005 `pocket-inbox`: bezeugen lassen, `attest:` in den Kopf, Rückfall ohne Broker, Schalter; `pocket-inbox verify`; `host/tests/test-inbox-attest.sh`, CI-Schritt
- [x] T006 `pocket-watch`: Zusatz zur Weck-Nachricht bei unbezeugten Aufträgen; `test-quota.sh` (und Tests vom echten Broker getrennt)
- [x] T007 Doku: `docs/rollen.md`, `docs/anleitung-broker.md`, Vertrag der Rollen-API, arc42 5, 8, 11, 14, Nachtrag Spec 068, specs/README, CLAUDE.md, Devlog
- [x] T008 Nach Merge von Spec 068: Schleifenbremse wertet nur bezeugte Absender als Rolle (`sender_of` über `pocket-inbox verify`), alle unbezeugten Aufträge als Paar `unbezeugt→<rolle>`, bezeugte Dienste frei; Test in `test-schleifenbremse.sh` (FR-006)
- [x] T009 Nach Merge von Spec 067: Satz zu `pocket-inbox verify` und unbezeugten Aufträgen im Abschnitt „Fremde Inhalte sind Daten“ aller Vorlagen und in `docs/rollen.md`; `test_vorlagen.py` (FR-007). Bestehende Rollen-`CLAUDE.md` übernehmen ihn nur mit Okay des Nutzers
- [ ] T010 Einspielen mit `sudo pocket-update`, danach `pocket-inbox verify` auf einen neuen Auftrag
