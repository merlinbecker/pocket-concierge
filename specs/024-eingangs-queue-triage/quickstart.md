# Kurzanleitung: Eingangs-Queue lokal

```bash
# Tests
python -m pytest -q eingang/tests server/tests/test_eingang_weiche.py
bash host/tests/test-eingang.sh

# Dienst lokal mit Attrappen (eigene Sockets, keine echte Triage)
export PQE_DATA=/tmp/pqe PQE_RUN_DIR=/tmp/pqe/run PQE_TRIAGE=aus PQE_CARD_CMD=true PQE_INBOX_CMD=true \
       PQE_QUOTA_CMD=true
mkdir -p /tmp/pqe/run
(cd eingang && ../server/.venv/bin/python -m pocket_eingang.serve) &
PQE_ROLE_SOCKET=/tmp/pqe/run/rolle.sock python3 eingang/pocket_eingang/client.py queue add "Idee: Testeintrag"
PQE_ROLE_SOCKET=/tmp/pqe/run/rolle.sock python3 eingang/pocket_eingang/client.py queue list

# pocket-server gegen die Queue (Modus queue)
PDC_EINGANG_MODE=queue PDC_EINGANG_SOCKET=/tmp/pqe/run/rolle.sock PDC_AGENT=echo PDC_ALLOW_LOCAL=1 \
  uvicorn main:app --app-dir server --port 8000
```

Auf dem Server: `pocket-queue status`, `pocket-ausgang kurz`, Seite `/eingang/`, Umleiten erst mit `sudo pocket-eingang-mode queue` (Anleitung: `docs/anleitung-eingang.md`).
