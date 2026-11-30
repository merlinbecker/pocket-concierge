# Quickstart: Rechte-Broker prüfen

## Lokal (ohne root, ohne Netz)

```bash
python3 -m venv /tmp/pkb && /tmp/pkb/bin/pip install -r broker/requirements.txt -r broker/requirements-dev.txt -r server/requirements.txt
/tmp/pkb/bin/python -m pytest -q broker/tests          # Attrappen; mit PKB_TEST_BAO=/pfad/bao auch echtes OpenBao
bash host/tests/test-broker.sh                          # OpenBao-Prüfung, Spool, Units
FRONTDOOR_NGINX=/usr/sbin/nginx PYTHON=/tmp/pkb/bin/python bash host/tests/frontdoor_integration.sh
shellcheck host/setup-host.sh host/bin/* host/lib/*.sh host/tests/*.sh
```

## Auf dem Host nach `sudo pocket-update`

```bash
pocket-broker status                    # Dienste laufen, Tresor „nicht eingerichtet“
systemctl is-active openbao pocket-broker pocket-broker-spool.path
sudo ss -xlp | grep -E 'openbao|pocket-broker'   # nur Unix-Sockets
sudo ss -ltnp | grep -c bao                      # 0: kein TCP-Port
pocket-secret status                    # aus einer Rolle: Identität rolle:<name>, Exit 75 solange nicht eingerichtet
```

Dann im Browser im Tailnet `/broker/`: Passkey anlegen, OpenBao initialisieren, Schlüssel sichern, Geheimnis eintragen. Anleitung: `docs/anleitung-broker.md`.
