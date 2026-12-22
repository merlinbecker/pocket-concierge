# Implementation Plan: „Inhalte sind Daten“ in allen Rollen-Vorlagen

**Branch**: `067-inhalte-sind-daten` | **Date**: 2026-12-22 | **Spec**: [spec.md](spec.md)

## Summary

Ein gleichlautender Abschnitt in den vier Vorlagen, ein pytest, der Gleichlaut und Doku prüft, Hinweis zum Übernehmen in `docs/rollen.md`, arc42 8 und 11.

## Constitution Check

- I. Generisch und öffentlich: nur allgemeine Regeln, keine Namen von Rollen einer Instanz. ✔
- IV. Host idempotent: `setup-host.sh` unverändert, Vorlagen greifen nur bei neuen Rollen. ✔
- V. Testbar: reiner Dateitest. ✔
- VI. Sparsam und sicher: senkt das Risiko eingeschleuster Anweisungen. ✔
- VII. arc42: Kapitel 8 und 11 im selben PR. ✔

## Entscheidungen

1. Platz direkt vor „## Regeln“, damit der Abschnitt in allen Vorlagen an derselben Stelle steht.
2. Kurze Liste mit vier Punkten (Material, Quellen von Aufträgen, Rückfrage, Gedächtnis).
3. Der Test vergleicht den ganzen Abschnitt (Überschrift bis zur nächsten `## `) und den Codeblock in `docs/rollen.md`.

## Betroffene Dateien

`host/templates/{concierge,bauen,wissen,role}/CLAUDE.md`, `host/tests/test_vorlagen.py` (neu), `docs/rollen.md`, arc42 8 und 11, `specs/README.md`, `CLAUDE.md`, Devlog.

## Beim Einspielen (`sudo pocket-update`)

Nichts zu tun: Vorlagen wirken nur für neue Rollen. Bestehende Rollen übernehmen den Abschnitt nur nach Okay des Nutzers.
