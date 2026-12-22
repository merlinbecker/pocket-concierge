# Implementation Plan: Inbox mit bezeugtem Absender

**Branch**: `069-inbox-absender` | **Date**: 2026-12-22 | **Spec**: [spec.md](spec.md) | **Research**: [research.md](research.md)

## Summary

Der Rechte-Broker bekommt in der Rollen-API `POST /v1/inbox/attest`. `pocket-inbox` lässt die Prüfsumme jedes Auftrags dort bezeugen; der Broker bestimmt den Absender am Socket und unterschreibt mit Ed25519 (`openssl`). Die Unterschrift steht als `attest:` im Kopf. `pocket-inbox verify` prüft offline mit dem öffentlichen Schlüssel, der Watcher nennt unbezeugte Aufträge beim Wecken. Fällt der Broker aus, wird unbezeugt zugestellt.

## Constitution Check

- I. Generisch und öffentlich: nur Platzhalter und generische Rollennamen; keine Wege zu offenen Lücken. ✔
- III. Robust: nie Nachrichten verlieren, Zeitgrenze 5 s, alte Aufträge bleiben lesbar. ✔
- IV. Host idempotent: Schlüssel einmal, danach nur Abgleich des öffentlichen Teils; shellcheck sauber. ✔
- V. Testbar ohne echte Abhängigkeiten: Broker-Modul und `openssl` echt, Identität im Test vorgegeben, Attrappen für tmux; Tests nie gegen den echten Broker (`POCKET_INBOX_ATTEST_SOCKET`). ✔
- VI. Sicher: Identität bezeugt der Kernel, privater Schlüssel nur unter der Broker-Kennung; keine neue Python-Abhängigkeit. ✔
- VII. arc42 im selben PR: Kapitel 5, 8, 11 und 14. ✔

## Entscheidungen

1. **Bezeugen statt verhindern** (research.md, 1).
2. **Ed25519 über `openssl`** statt `cryptography`/PyNaCl (research.md, 3).
3. **Markieren statt ablehnen** bei abweichendem `--from` (research.md, 6).
4. **Dienste dürfen den Absender wählen**, Terminal und root gelten nicht als Rollen-Absender (research.md, 5).
5. **Schleifenbremse und Vorlagen im selben PR**, nachdem Spec 067/068 während der Arbeit auf `main` kamen: Die Bremse glaubt nur bezeugten Absendern, Unbezeugtes ist ein eigenes Paar; ohne öffentlichen Schlüssel bleibt sie wie in Spec 068.

## Betroffene Dateien

`broker/pocket_broker/attest.py` (neu), `config.py`, `core.py`, `roleapi.py`; `host/bin/pocket-inbox`, `host/bin/pocket-watch`, `host/lib/broker.sh`, `host/setup-host.sh`; `host/templates/*/CLAUDE.md`; Tests `broker/tests/test_attest.py`, `host/tests/test-inbox-attest.sh` (neu), `test-broker.sh`, `test-quota.sh`, `test-schleifenbremse.sh`, `test_vorlagen.py`; CI `.github/workflows/host.yml`; Doku `docs/rollen.md`, `docs/anleitung-broker.md`, `specs/005-rechte-broker/contracts/role-api.md`, arc42 5, 8, 11 und 14, Spec 068 (Nachtrag), `specs/README.md`, `CLAUDE.md`, Devlog.

## Beim Einspielen (`sudo pocket-update`)

- `setup_broker` erzeugt einmal `/var/lib/pocket-broker/inbox-attest.key` und schreibt `/etc/pocket-concierge/inbox-attest.pub`; danach startet es den Broker wie immer neu (neuer Endpunkt).
- `pocket-inbox` und `pocket-watch` sind wie immer per Symlink in `/usr/local/bin` sofort aktiv; der Watcher-Dienst startet neu.
- Ab dann tragen neue Aufträge `attest:`. Liegende Aufträge sind unbezeugt; der Watcher nennt sie beim nächsten Wecken einmal.
- Mit H1 braucht das Update eine Freigabe (`host/`, `broker/`).
