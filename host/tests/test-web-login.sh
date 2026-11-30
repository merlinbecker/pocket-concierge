#!/usr/bin/env bash
# Test für pocket-web-login (Spec 015, Teil B) mit Attrappen für systemctl und curl, einer Kopie von server.env,
# einer Credential-Datei wie vom Rechte-Broker und einer leeren Datenbank. Braucht Python mit argon2-cffi
# (server/.venv oder POCKET_WEB_PYTHON) und jq.
#
#   bash host/tests/test-web-login.sh

set -uo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CMD="$HERE/../bin/pocket-web-login"
PWCMD="$HERE/../bin/pocket-web-password"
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
"$PY" -c 'import argon2' 2>/dev/null || { echo "Python mit argon2-cffi fehlt ($PY)"; exit 1; }

mkdir -p "$W/bin" "$W/cred"
printf '#!/usr/bin/env bash\necho "$*" >> "%s/systemctl"\n' "$W" > "$W/bin/systemctl"
printf '#!/usr/bin/env bash\ncat "%s/health.json" 2>/dev/null || exit 7\n' "$W" > "$W/bin/curl"
chmod +x "$W/bin/systemctl" "$W/bin/curl"
export PATH="$W/bin:$PATH"

SECRET="GEHEIM-client-secret-0123"
cat > "$W/pocket-concierge.env" <<EOF
POCKET_CONCIERGE_USER=$(id -un)
POCKET_CONCIERGE_ROLES=concierge
EOF
printf '%s\n' 'PDC_TOKEN=bleibt' 'PDC_ALLOWED_LOGINS=nutzer@example.org' 'PDC_WEB_PASSWORD_HASH=' > "$W/server.env"
printf '# Von setup-host.sh verwaltet\nPDC_WEB_ORIGIN=https://knoten.example.invalid:8443\n' > "$W/web-origin.env"
"$PY" -c 'import sqlite3, sys; sqlite3.connect(sys.argv[1]).close()' "$W/pdc.db"
export POCKET_CONCIERGE_ENV_FILE="$W/pocket-concierge.env" POCKET_CONCIERGE_SERVER_ENV="$W/server.env" \
  POCKET_CARD_ENV="$W/card.env" POCKET_WEB_PYTHON="$PY" POCKET_WEB_CRED_FILE="$W/cred/github-oauth" \
  POCKET_WEB_ORIGIN_FILE="$W/web-origin.env" POCKET_WEB_DB="$W/pdc.db" POCKET_WEB_RUNAS=0 POCKET_WEB_LOGIN_ROOT_OK=1

cred() { printf 'PDC_GITHUB_CLIENT_ID=Ov23liTEST\nPDC_GITHUB_CLIENT_SECRET=%s\nPDC_GITHUB_ALLOWED_ID=%s\n' "$SECRET" "${1:-4242}" > "$W/cred/github-oauth"; chmod "${2:-600}" "$W/cred/github-oauth"; }
# health <ready> <login-alter-in-sekunden|-> [<2fa>] [<access>]
health() {
  local logins='{}'
  [[ $2 != - ]] && logins="{\"public\":{\"ts\":$(($(date +%s) - $2)),\"two_fa\":${3:-true}}}"
  printf '{"ok":true,"access":"%s","web":{"mode":"both","sessions":1,"emergency":true,"github":{"active":%s,"ready":%s,"problem":"%s","logins":%s}}}' \
    "${4:-open}" "$1" "$1" "$([[ $1 == true ]] || echo 'PDC_WEB_ORIGIN fehlt')" "$logins" > "$W/health.json"
}
mode() { sed -n 's/^PDC_WEB_LOGIN_MODE=//p' "$W/server.env" | tail -1; }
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
cred
health false -
run "$CMD" check
expect_rc "check: Server lehnt ab → Exit 1" "$rc" 1
has "check: Grund vom Server" "$out" "PDC_WEB_ORIGIN fehlt"
health true -
run "$CMD" check
expect_rc "check ohne Probe-Anmeldung: Exit 1" "$rc" 1
has "check: nächster Schritt switch both" "$out" "switch both"
has "check: Adresse zur Probe" "$out" "https://knoten.example.invalid:8443/login"
hasnt "check: kein Secret in der Ausgabe" "$out" "$SECRET"

# --- switch ---------------------------------------------------------------------------------------
run "$CMD" switch github
expect_rc "switch github ohne Probe-Anmeldung: verweigert" "$rc" 1
if [[ -z $(mode) ]]; then ok "Modus unverändert"; else fail "Modus unverändert ($(mode))"; fi
: > "$W/systemctl"
run "$CMD" switch both
expect_rc "switch both" "$rc" 0
if [[ $(mode) == both ]]; then ok "Modus both in server.env"; else fail "Modus both ($(mode))"; fi
has "switch both: Neustart" "$(cat "$W/systemctl")" "try-restart pocket-server.service"
if grep -q '^PDC_TOKEN=bleibt$' "$W/server.env"; then ok "andere Zeilen bleiben"; else fail "andere Zeilen bleiben"; fi
if [[ $(stat -c %a "$W/server.env") == 600 ]]; then ok "server.env 0600"; else fail "server.env 0600"; fi

health true $((25 * 3600))
run "$CMD" switch github
expect_rc "switch github mit alter Anmeldung (25 h): verweigert" "$rc" 1
health true 60 false
run "$CMD" switch github
expect_rc "switch github ohne 2FA-Nachweis: verweigert" "$rc" 1
health true 60 true closed
run "$CMD" switch github
expect_rc "switch github ohne Notzugang (Allowlist leer): verweigert" "$rc" 1
has "switch github: Grund Notzugang" "$out" "Notzugang"
health true 60
run "$CMD" check
expect_rc "check nach Probe-Anmeldung: Exit 0" "$rc" 0
has "check: bereit für switch github" "$out" "switch github"
run "$CMD" switch github
expect_rc "switch github" "$rc" 0
if [[ $(mode) == github ]]; then ok "Modus github"; else fail "Modus github ($(mode))"; fi

run "$CMD" switch password
expect_rc "switch password ohne Passwort: verweigert" "$rc" 1
run "$CMD" switch nix
expect_rc "switch mit unbekanntem Modus: Exit 2" "$rc" 2

# Gemeinsamer Eingang auf 443: zurück auf Passwort nur mit --force
echo "POCKET_CONCIERGE_SERVER_FUNNEL_PORT=443" >> "$W/pocket-concierge.env"
run "$CMD" switch both
expect_rc "443: switch both ohne --force verweigert" "$rc" 1
has "443: Hinweis auf Notzugang" "$out" "emergency"
run "$CMD" switch both --force
expect_rc "443: switch both --force" "$rc" 0
if [[ $(mode) == both ]]; then ok "443: Modus both mit --force"; else fail "443: Modus ($(mode))"; fi
sed -i '/FUNNEL_PORT=443/d' "$W/pocket-concierge.env"

# pocket-web-password schaltet github → both
"$CMD" switch github >/dev/null 2>&1
POCKET_WEB_PASSWORD_ROOT_OK=1 "$PWCMD" >/dev/null 2>&1
if [[ $(mode) == both ]]; then ok "pocket-web-password: github → both"; else fail "pocket-web-password: github → both ($(mode))"; fi
if grep -q "^PDC_WEB_PASSWORD_HASH='\$argon2id" "$W/server.env"; then ok "pocket-web-password: Hash gesetzt"; else fail "Hash gesetzt"; fi
run "$CMD" switch password
expect_rc "switch password mit Passwort" "$rc" 0

# --- emergency, status, logout-all ----------------------------------------------------------------------
run "$CMD" emergency
expect_rc "emergency" "$rc" 0
has "emergency: Link im Tailnet ohne Port" "$out" "https://knoten.example.invalid/auth/emergency?t="
t="$(printf '%s\n' "$out" | sed -n 's/.*auth\/emergency?t=\([A-Za-z0-9_-]*\).*/\1/p' | head -1)"
n="$("$PY" -c 'import sqlite3, sys; print(sqlite3.connect(sys.argv[1]).execute("select count(*) from web_emergency").fetchone()[0])' "$W/pdc.db")"
if [[ $n == 1 && ${#t} -ge 43 ]]; then ok "emergency: ein Einmalwert in der Datenbank"; else fail "emergency: Datenbank ($n, ${#t})"; fi
if grep -rqs -- "$t" "$W/pdc.db" "$W/server.env"; then fail "emergency: Klartext gespeichert"; else ok "emergency: nur Hash gespeichert"; fi

run "$CMD" status
has "status: Modus" "$out" "Modus:          password"
has "status: Zugangsdaten" "$out" "vorhanden"
has "status: GitHub-Anmeldung" "$out" "GitHub-Login:   public"
hasnt "status: kein Secret" "$out" "$SECRET"
hasnt "status: keine Konto-ID" "$out" "4242"

: > "$W/systemctl"
run "$CMD" logout-all
if grep -q '^PDC_WEB_SESSIONS_NOT_BEFORE=[0-9]' "$W/server.env"; then ok "logout-all"; else fail "logout-all"; fi

POCKET_WEB_LOGIN_ROOT_OK=0 run "$CMD" switch both
if [[ $EUID -ne 0 ]]; then expect_rc "ohne root: verweigert" "$rc" 1; fi
run "$CMD"
expect_rc "ohne Befehl: Exit 2" "$rc" 2

if ((fails)); then printf '\n%d Fehler\n' "$fails"; exit 1; fi
printf '\nAlle Tests bestanden.\n'
