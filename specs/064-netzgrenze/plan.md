# Implementation Plan: Netzgrenze

**Branch**: `064-netzgrenze` | **Date**: 2026-12-22 | **Spec**: [spec.md](spec.md) | **Research**: [research.md](research.md)

## Summary

Neues Host-Werkzeug `pocket-netzgrenze` im Stil von `pocket-hardening`: Logik in `host/lib/netzgrenze.sh` (Einstellungen, Vorbedingungen, Sicherung, Einschalten, Rückweg, Totmannschalter, Statuszeile), dünner Befehl `host/bin/pocket-netzgrenze`. UFW mit den Regeln aus der Tailscale-Anleitung, sshd-Drop-in `00-pocket-netzgrenze.conf`, Prüfung des Ergebnisses mit `sshd -T`, Totmannschalter über `systemd-run`. `pocket-status` zeigt eine Zeile, `setup-host.sh` schaltet nur mit `POCKET_CONCIERGE_NETZGRENZE=1` ein.

## Constitution Check

- I. Generisch und öffentlich: keine Adressen, Namen oder Hosts; Tests mit Dokumentationsadressen (RFC 5737/3849) und dem Tailnet-Bereich. ✔
- IV. Host idempotent: zweites `an` ändert die Sicherung nicht, zweites `aus` ist ein No-op; `pocket-update` stellt nichts um (Schalter Standard 0, nie automatischer Rückweg). shellcheck-sauber. ✔
- V. Testbar ohne echte Abhängigkeiten: Attrappen für `ufw`, `sshd`, `tailscale`, `ip`, `ss`, `systemctl`, `systemd-run`; alle Pfade über `POCKET_*` in einen temporären Ordner umgelenkt. Wirkung auf dem echten Server erst nach dem Test dort bestätigt (Anleitung). ✔
- VI. Sparsam und sicher: keine neue Abhängigkeit außer `ufw` (Ubuntu-Standard). ✔
- VII. arc42 im selben PR: Kapitel 7 (Netzgrenze), 15 (Schalter). ✔

## Entscheidungen

1. **Ergebnis prüfen statt Annahmen**: Nach dem Drop-in `sshd -t` (Syntax) und `sshd -T` (wirksame Werte). Weicht etwas ab, vollständiger Rückweg.
2. **Reihenfolge**: Sicherung → Drop-in prüfen → UFW → sshd neu laden. Scheitert ein Schritt, derselbe Rückweg wie bei `aus`.
3. **Rückweg aus Dateien**: UFW-Zustand (aktiv/inaktiv) plus `ufw.conf`, `user.rules`, `user6.rules`, `/etc/default/ufw` byte-gleich zurück; war UFW aktiv, `ufw reload`, sonst `ufw --force disable`. Kein `ufw reset` (würde fremde Regeln verwerfen).
4. **Totmannschalter** als flüchtige systemd-Units, Frist 60–3600 s; `bestaetigen` stoppt den Timer. Scheitert `systemd-run`, sofort zurück.
5. **Öffentliche SSH-Sitzungen** erkennt `ss` (lokale Adresse nicht im Tailnet/Loopback); dann nur mit `--probe` oder `--trotzdem`.
6. **`try-reload-or-restart ssh.service`**: Unter Ubuntu 24.04 startet `ssh.socket` den Dienst bei Bedarf; läuft er nicht, liest der nächste Start das Drop-in. `ssh.socket` selbst bleibt unverändert (Port und Adressen ändern sich nicht).
7. **Status ohne root** aus `ufw.conf` (lesbar), Drop-in, Marker in `/var/lib/pocket-concierge/netzgrenze/` (0755, Sicherung 0700).

## Betroffene Dateien

`host/lib/netzgrenze.sh` (neu), `host/bin/pocket-netzgrenze` (neu), `host/bin/pocket-status`, `host/setup-host.sh`, `host/tests/test-netzgrenze.sh` (neu), `.github/workflows/host.yml`, `docs/anleitung-netzgrenze.md` (neu), arc42 7 und 15, `specs/README.md`, `CLAUDE.md`, Devlog.

## Beim Einspielen (`sudo pocket-update`)

- `pocket-netzgrenze` kommt als Symlink nach `/usr/local/bin`, `pocket-status` zeigt `Netzgrenze: aus`. Sonst ändert sich nichts: kein Schalter, keine Unit, keine Regel.
- Einschalten ist ein bewusster Schritt: `sudo pocket-netzgrenze an --probe 300` (Anleitung).
