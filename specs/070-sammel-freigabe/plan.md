# Implementation Plan: Sammel-Eintrag für Repos je Rolle

**Branch**: `070-sammel-freigabe` | **Date**: 2026-12-22 | **Spec**: [spec.md](spec.md)

## Summary

`GitHub.add_repos` prüft Identität, Regeln und Größe vorab und ruft je Repo `add_repo` auf, außer das Repo ist für die Identität schon bestätigt. Neuer Endpunkt `POST /broker/api/github/repos/bulk` in `web.py` neben dem Einzel-Eintrag (gleiche Middleware). `suggestions()` blättert durch `/user/repos`; der Endpunkt gibt die Ausnahmen aus `Config.github_bulk_exclude` mit. Die Seite bekommt unter „Repos je Rolle“ einen aufklappbaren Bereich „Mehrere Repos auf einmal“.

## Constitution Check

- I. Generisch und öffentlich: Ausnahmen nur aus der Umgebung, im Repo nur Platzhalter (`owner/privat`). ✔
- V. Testbar: Attrappe von GitHub mit Seiten, Tests für Zugang, Teilfehler, Bestand, Regeln, Protokoll, Konfiguration. ✔
- VI. Sicher: nur Eigentümer über die Web-App, nichts am Rollen-Socket, je Repo ein Protokolleintrag. ✔
- VII. Doku im selben PR: Anleitung GitHub über den Broker, arc42 Anhang (Schalter). ✔

## Entscheidungen

1. **Kein Platzhalter „alle“**: Jede Zeile ist ein konkretes Repo; später angelegte Repos brauchen einen neuen Eintrag.
2. **Bestand vom Server geschützt**: Auch wenn die Seite veraltet ist, überschreibt der Sammel-Eintrag keine bestätigten Regeln.
3. **Ausnahmen als Vorauswahl**, nicht als Sperre: Der Nutzer entscheidet.
4. **Seiten begrenzt** auf 10 × 100 Repos, damit ein Aufruf GitHub nicht unnötig belastet.

## Betroffene Dateien

`broker/pocket_broker/config.py`, `github/service.py`, `web.py`, `static/index.html`, `static/github.js`, `static/style.css`; `host/lib/broker.sh`; Tests `broker/tests/test_github_bulk.py`, `github_fakes.py`, `host/tests/test-broker.sh`; Doku `docs/anleitung-github-broker.md`, `docs/arc42/15-anhang.md`, `specs/README.md`, `CLAUDE.md`, Devlog.

## Beim Einspielen (`sudo pocket-update`)

- `setup_broker` schreibt `broker.env` neu (mit `PKB_GITHUB_BULK_EXCLUDE` nur, wenn gesetzt) und startet `pocket-broker` wie bei jedem Update neu. OpenBao bleibt unberührt, der Tresor bleibt entsperrt.
- Mit H1 braucht das Update eine Freigabe (`broker/`, `host/`).
