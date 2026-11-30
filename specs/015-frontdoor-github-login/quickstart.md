# Quickstart: Spec 015 prüfen

Teil A (gebaut):

```bash
cd server && .venv/bin/python -m pytest -q tests            # u. a. tests/test_github_login.py (GitHub als Attrappe)
```

Von Hand gegen einen lokalen Server (ohne echtes GitHub kommt man nur bis zur Weiterleitung):

```bash
printf 'PDC_GITHUB_CLIENT_ID=x\nPDC_GITHUB_CLIENT_SECRET=y\nPDC_GITHUB_ALLOWED_ID=1\n' > /tmp/gh && chmod 600 /tmp/gh
PDC_WEB_LOGIN_MODE=both PDC_GITHUB_CREDENTIAL_FILE=/tmp/gh PDC_WEB_ORIGIN=https://knoten.example.invalid \
  PDC_ALLOW_LOCAL=1 PDC_AGENT=echo uvicorn main:app
```

Ohne `PDC_WEB_LOGIN_MODE` bleibt alles wie vor Spec 015 (`/auth/methods` → `"mode": "password"`).

Teil B (Eingang auf 443, `pocket-web-login`, Notzugang): zurückgestellt, siehe [spec.md](spec.md), „Umplanung“.
