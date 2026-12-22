# Implementation Plan: Tailnet-Tür nicht fälschbar

**Branch**: `065-tailnet-tuer` | **Date**: 2026-12-22 | **Spec**: [spec.md](spec.md) | **Research**: [research.md](research.md)

## Summary

Ein Schalter (`POCKET_CONCIERGE_TAILNET_SOCKET`, Standard 0) verlegt den Tailnet-Eingang der Frontdoor von `127.0.0.1:8080` auf einen Unix-Socket im Laufzeitordner der Frontdoor, auf den `tailscale serve` (und im gemeinsamen Eingang Funnel) zeigt. pocket-server bekommt einen Socket nur für die Frontdoor mit Wächter und glaubt die Tailnet-Identität nur noch dort. Die Web-Sockets von Broker, Kartenverteiler und Queue lassen nur die Frontdoor zu. Alles über eine Datei `tailnet-tuer.env`, die `setup-host.sh` aus dem Schalter schreibt.

## Constitution Check

- I. Generisch und öffentlich: nur Platzhalter, keine Namen, keine Adressen; die Recherche zitiert keine Werte des Servers. ✔
- III. Robust: fail-closed (ohne Frontdoor im Tailnet 403 statt fälschbar), kurze Unterbrechung beim Umschalten dokumentiert. ✔
- IV. Host idempotent: Datei nur bei Änderung, Neustarts nur bei Änderung, Schalter nie durch `pocket-update`. ✔
- V. Testbar ohne echte Abhängigkeiten: echtes nginx und pocket-server im Temp-Ordner, `tailscale` als Attrappe, Wächter mit Attrappe der Identität. ✔
- VI. Sicher: Kernel bezeugt die Gegenseite, kein neues Geheimnis. ✔
- VII. arc42 im selben PR: Kapitel 7, 8, 11, 13. ✔

## Entscheidungen

1. **Unix-Socket mit Wächter statt Geheimnis-Kopfzeile** (research.md, Abschnitt 2).
2. **Port 8080 fällt mit dem Schalter weg**, statt als „nicht Tailnet“ weiterzulaufen: Niemand außer tailscaled brauchte ihn; ein Eingang weniger ist weniger zu prüfen.
3. **Host aus `X-Forwarded-Host` am Socket** (tailscaled schickt `localhost`).
4. **pocket-site übernimmt den Schalter nie** (Kennzeichen in der aktiven Konfiguration, wie beim gemeinsamen Eingang), sonst stünde nginx am Socket, bevor `tailscale serve` und pocket-server so weit sind.
5. **Broker `PKB_WEB_PEER` auch ohne H1**, damit der Schalter vor H1 vollständig wirkt; mit H1 nie leer.
6. **Zusatz aus der Sicherheitsprüfung:** `server/web/` aus der H1-Positivliste.

## Betroffene Dateien

`host/lib/frontdoor.py`, `host/lib/frontdoor.sh`, `host/lib/funnel.sh`, `host/lib/hardening.sh`, `host/setup-host.sh`, `host/bin/pocket-status`, `host/bin/pocket-update` (Kommentar), Units `pocket-server`, `pocket-broker`, `pocket-karten`, `pocket-eingang`; `server/serve.py`, `server/main.py`, `server/peer.py` (neu, Kopie); `broker/pocket_broker/config.py`; Tests `host/tests/{test_frontdoor_generator.py, frontdoor_integration.sh, test-funnel.sh, test-hardening.sh, test-pocket-site.sh}`, `server/tests/test_tailnet_tuer.py`, `broker/tests/test_priv.py`; Doku `docs/anleitung-tailnet-tuer.md` (neu), `docs/anleitung-haertung.md`, arc42 7, 8, 11, 13, Spec 016 (Nachtrag), `specs/README.md`, `CLAUDE.md`, Devlog.

## Beim Einspielen (`sudo pocket-update`)

- Schalter fehlt → 0: `tailnet-tuer.env` entsteht nur mit Kommentar; die Units lesen sie, nichts ändert sich. Neue `RuntimeDirectory=pocket-server` ist leer.
- Mit H1 aktiv braucht dieses Update eine Freigabe (Änderungen in `host/`, `server/`, `broker/`).
- Erst danach schaltet der Nutzer nach der Anleitung um.
