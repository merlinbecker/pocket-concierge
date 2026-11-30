#!/usr/bin/env bash
# Test für pocket-web-login (Spec 015 mit Nachtrag vom 2026-11-30) mit Attrappen für systemctl und curl, einer
# Kopie von server.env, einer Credential-Datei wie vom Rechte-Broker und einer leeren Datenbank.
# Braucht Python (server/.venv oder POCKET_WEB_PYTHON) und jq.
#
#   bash host/tests/test-web-login.sh

set -uo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CMD="$HERE/../bin/pocket-web-login"
W="$(mktemp -d)"
trap 'rm -rf "$W"' EXIT

fails=0
ok() { printf 'ok   %s\n' "$1"; }
fail() { printf 'FAIL %s\n' "$1"; fails=$((fails + 1)); }
expect_rc() { if [[ $2 == "$3" ]]; then ok "$1"; else fail "$1 (Exit $2, erwartet $3)"; fi; }
has() { if [[ $2 == *"$3"* ]]; then ok "$1"; else fail "$1 (fehlt: $3)"; printf '%s\n' "$2" | sed 's/^/     | /'; fi; }
hasnt() { if [[ $2 != *"$3"* ]]; then ok "$1"; else fail "$1 (enthält: $3)"; fi; }

PY="${POCKET_WEB_PYTHON:-}"
[[ -z $PY && -x $HERE/../../server/.venv/bin/python ]] && PY="$HERE/../../server/.venv/bin/python"
PY="${PY:-python3}"

mkdir -p "$W/bin" "$W/cred"
printf '#!/usr/bin/env bash\necho "$*" >> "%s/systemctl"\n' "$W" > "$W/bin/systemctl"
printf '#!/usr/bin/env bash\ncat "%s/health.json" 2>/dev/null || exit 7\n' "$W" > "$W/bin/curl"
chmod +x "$W/bin/systemctl" "$W/bin/curl"
export PATH="$W/bin:$PATH"

SECRET="GEHEIM-client-secret-0123"
cat > "$W/pocket-concierge.env" <<EOT
POCKET_CONCIERGE_USER=$(id -un)
POCKET_CONCIERGE_ROLES=concierge
EOT
printf '%s\n' 'PDC_TOKEN=bleibt' 'PDC_ALLOWED_LOGINS=nutzer@example.org' > "$W/server.env"
printf '# Von setup-host.sh verwaltet\nPDC_WEB_ORIGIN=https://knoten.example.invalid:8443\n' > "$W/web-origin.env"
"$PY" -c 'import sqlite3, sys; sqlite3.connect(sys.argv[1]).close()' "$W/pdc.db"
export POCKET_CONCIERGE_ENV_FILE="$W/pocket-concierge.env" POCKET_CONCIERGE_SERVER_ENV="$W/server.env" \
  POCKET_CARD_ENV="$W/card.env" POCKET_WEB_PYTHON="$PY" POCKET_WEB_CRED_FILE="$W/cred/github-oauth" \
  POCKET_WEB_ORIGIN_FILE="$W/web-origin.env" POCKET_WEB_DB="$W/pdc.db" POCKET_WEB_RUNAS=0 POCKET_WEB_LOGIN_ROOT_OK=1

cred() {
  if [[ ${1:-4242} == ohne ]]; then
    printf 'PDC_GITHUB_CLIENT_ID=Ov23liTEST\nPDC_GITHUB_CLIENT_SECRET=%s\n' "$SECRET" > "$W/cred/github-oauth"
  else
    printf 'PDC_GITHUB_CLIENT_ID=Ov23liTEST\nPDC_GITHUB_CLIENT_SECRET=%s\nPDC_GITHUB_ALLOWED_ID=%s\n' "$SECRET" "${1:-4242}" > "$W/cred/github-oauth"
  fi
  chmod "${2:-600}" "$W/cred/github-oauth"
}
# health <ready> <probe-alter-in-sekunden|->
health() {
  local probed=0 logins='{}'
  if [[ $2 != - ]]; then
    probed=$(($(date +%s) - $2))
    logins="{\"public\":{\"ts\":$probed,\"two_fa\":true}}"
  fi
  printf '{"ok":true,"access":"open","web":{"sessions":1,"emergency":true,"tailnet":"tailscale","github":{"active":%s,"ready":%s,"problem":"%s","logins":%s,"probed":%s}}}' \
    "$1" "$1" "$([[ $1 == true ]] || echo 'PDC_WEB_ORIGIN fehlt')" "$logins" "$probed" > "$W/health.json"
}
run() { out="$("$@" 2>&1)"; rc=$?; }

# --- check --------------------------------------------------------------------------------------
run "$CMD" check
expect_rc "check ohne Datei: Exit 1" "$rc" 1
has "check ohne Datei: Grund" "$out" "Credential-Datei fehlt"
cred 4242 644
run "$CMD" check
has "check: Datei für andere lesbar" "$out" "Gruppe oder Andere"
cred abc
run "$CMD" check
has "check: Konto-ID keine Zahl" "$out" "keine Zahl"
cred ohne
run "$CMD" check
has "check: ohne Konto-ID und ohne Kontenliste" "$out" "github-accounts"
printf '{"version":1,"accounts":[{"id":4242,"owner":true}]}' > "$W/cred/github-accounts"
chmod 600 "$W/cred/github-accounts"
health true -
run "$CMD" check
has "check: Kontenliste statt PDC_GITHUB_ALLOWED_ID" "$out" "ok    Zugangsdaten"
rm -f "$W/cred/github-accounts"
cred
health false -
run "$CMD" check
expect_rc "check: Server lehnt ab → Exit 1" "$rc" 1
has "check: Grund vom Server" "$out" "PDC_WEB_ORIGIN fehlt"
health true -
run "$CMD" check
expect_rc "check ohne Probe-Anmeldung: Exit 1" "$rc" 1
has "check: Adresse zur Probe" "$out" "https://knoten.example.invalid:8443/login"
hasnt "check: kein Secret in der Ausgabe" "$out" "$SECRET"
hasnt "check: kein Modus mehr" "$out" "switch"
health true 600
run "$CMD" check
expect_rc "check nach Probe-Anmeldung: Exit 0" "$rc" 0
has "check: bereit für 443" "$out" "POCKET_CONCIERGE_SERVER_FUNNEL_PORT=443"
health true $((200 * 86400))
run "$CMD" check
expect_rc "check: Probe-Anmeldung bleibt vermerkt (auch alt)" "$rc" 0

# --- switch entfällt --------------------------------------------------------------------------------
run "$CMD" switch github
expect_rc "switch: entfällt" "$rc" 1
has "switch: Hinweis" "$out" "keine Anmeldemodi"
if ! grep -q PDC_WEB_LOGIN_MODE "$W/server.env"; then ok "server.env unverändert"; else fail "server.env unverändert"; fi

# --- emergency, status, logout-all ----------------------------------------------------------------------
run "$CMD" emergency
expect_rc "emergency" "$rc" 0
has "emergency: nur lokal über SSH-Tunnel" "$out" "http://localhost:8000/auth/emergency?t="
hasnt "emergency: kein Link im Tailnet" "$out" "https://knoten.example.invalid/auth/emergency"
t="$(printf '%s\n' "$out" | sed -n 's/.*auth\/emergency?t=\([A-Za-z0-9_-]*\).*/\1/p' | head -1)"
n="$("$PY" -c 'import sqlite3, sys; print(sqlite3.connect(sys.argv[1]).execute("select count(*) from web_emergency").fetchone()[0])' "$W/pdc.db")"
if [[ $n == 1 && ${#t} -ge 43 ]]; then ok "emergency: ein Einmalwert in der Datenbank"; else fail "emergency: Datenbank ($n, ${#t})"; fi
if grep -rqs -- "$t" "$W/pdc.db" "$W/server.env"; then fail "emergency: Klartext gespeichert"; else ok "emergency: nur Hash gespeichert"; fi

health true 600
run "$CMD" status
has "status: Tailnet" "$out" "Tailscale-Identität"
has "status: Zugangsdaten" "$out" "vorhanden"
has "status: Probe-Login" "$out" "Probe-Login:"
has "status: GitHub-Anmeldung" "$out" "GitHub-Login:   public"
hasnt "status: kein Secret" "$out" "$SECRET"
hasnt "status: keine Konto-ID" "$out" "4242"

: > "$W/systemctl"
run "$CMD" logout-all
if grep -q '^PDC_WEB_SESSIONS_NOT_BEFORE=[0-9]' "$W/server.env"; then ok "logout-all"; else fail "logout-all"; fi
has "logout-all: Neustart" "$(cat "$W/systemctl")" "try-restart pocket-server.service"
if [[ $(stat -c %a "$W/server.env") == 600 ]]; then ok "server.env 0600"; else fail "server.env 0600"; fi

POCKET_WEB_LOGIN_ROOT_OK=0 run "$CMD" check
if [[ $EUID -ne 0 ]]; then expect_rc "ohne root: verweigert" "$rc" 1; fi
run "$CMD"
expect_rc "ohne Befehl: Exit 2" "$rc" 2

if ((fails)); then printf '\n%d Fehler\n' "$fails"; exit 1; fi
printf '\nAlle Tests bestanden.\n'
