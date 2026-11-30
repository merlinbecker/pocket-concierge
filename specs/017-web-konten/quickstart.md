# Quickstart: Weitere GitHub-Konten

1. Tests: `pytest -q broker/tests server/tests host/tests`, `bash host/tests/test-web-login.sh`, `FRONTDOOR_NGINX=/usr/sbin/nginx PYTHON=… bash host/tests/frontdoor_integration.sh`.
2. Auf dem Server nach `sudo pocket-update`: `/broker/` öffnen, Abschnitt „Webseite: GitHub-Konten“. Der Eigentümer erscheint (aus `PDC_GITHUB_ALLOWED_ID` übernommen).
3. Login eintragen → „Auflösen“ → Seiten wählen → „Hinzufügen“ → Passkey.
4. Prüfen: `sudo ls -l /etc/pocket-concierge/credentials/pocket-server/` zeigt `github-accounts` (0600). Das neue Konto meldet sich an der Webseite an.
5. Entfernen: „Entfernen“ → Passkey. Die Sitzung des Kontos endet bei der nächsten Anfrage.
