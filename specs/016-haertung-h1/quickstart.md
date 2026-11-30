# Quickstart: Härtung H1

Ausführlich: [`docs/anleitung-haertung.md`](../../docs/anleitung-haertung.md).

1. `POCKET_CONCIERGE_ADMIN_USER=<admin>` in `/etc/pocket-concierge/pocket-concierge.env`, dann `sudo pocket-hardening prepare`.
2. Mit der Admin-Kennung per SSH anmelden, `sudo pocket-hardening confirm-admin`.
3. Auf `/broker/` einen Passkey anlegen (falls noch nicht geschehen).
4. `sudo pocket-hardening check` → alles „ok“.
5. Als `<admin>`: `POCKET_CONCIERGE_HARDENING=1` setzen, `sudo pocket-update`.
6. Prüfen: `sudo pocket-hardening status`; als Agent `sudo -n id` scheitert, `sudo pocket-status` geht.
7. Rückweg als `<admin>`: `sudo pocket-hardening off`.

Tests: `bash host/tests/test-hardening.sh`, `pytest -q host/tests/test_privd.py broker/tests/test_priv.py`.
