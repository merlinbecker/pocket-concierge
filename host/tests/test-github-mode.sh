#!/usr/bin/env bash
# Host-Test für pocket-github-mode (Spec 022) mit Attrappen-Home, ohne root und ohne Netz:
#   - Abbruch ohne grüne Probe, nichts geändert
#   - Umstellen auf broker: Platzhalter, http_unix_socket, insteadOf, kein Credential-Helper, Sicherung 0600,
#     Inventur sauber, idempotent
#   - Rückweg direkt: alte Anmeldung exakt zurück, idempotent
#   - Rotation: erst nach Bestätigung im Broker, danach Rückweg ohne Sicherung
#   - pocket-github inventur nennt Fundorte, nie Werte
#
#   bash host/tests/test-github-mode.sh

# shellcheck disable=SC2016,SC2034  # Prüfungen als Text für eval (Variablen dort gelesen)
set -uo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(dirname "$(dirname "$HERE")")"
W="$(mktemp -d)"
trap 'rm -rf "$W"' EXIT

fails=0
ok() { printf 'ok   %s\n' "$1"; }
fail() { printf 'FAIL %s\n' "$1"; fails=$((fails + 1)); }
check() { if eval "$2"; then ok "$1"; else fail "$1"; fi; }
log() { :; }
warn() { printf 'warn: %s\n' "$*" >>"$W/warn.log"; }

TOKEN="github_pat_11TESTWERT0123456789_abcdefghijklmnopqrstuvwxyzABCDEFGHIJ"
H="$W/home"
mkdir -p "$H/.config/gh" "$H/roles/bau/projekt/.git"
export GIT_CONFIG_NOSYSTEM=1
cat > "$H/.config/gh/hosts.yml" <<EOT
github.com:
    users:
        nutzer:
            oauth_token: $TOKEN
    git_protocol: https
    oauth_token: $TOKEN
    user: nutzer
EOT
printf 'version: "1"\ngit_protocol: https\n' > "$H/.config/gh/config.yml"
HOME="$H" git config --global --add credential.https://github.com.helper ""
HOME="$H" git config --global --add credential.https://github.com.helper "!/usr/bin/gh auth git-credential"
HOME="$H" git config --global user.name "Rolle"
printf 'https://nutzer:%s@github.com\nhttps://x:y@example.org\n' "$TOKEN" > "$H/.git-credentials"
printf '[remote "origin"]\n\turl = https://github.com/owner/projekt.git\n' > "$H/roles/bau/projekt/.git/config"
cp -a "$H" "$W/original"

export POCKET_GITHUB_AGENT_USER POCKET_GITHUB_AGENT_HOME="$H" POCKET_GITHUB_STATE_DIR="$W/state" \
  POCKET_BROKER_STATUS="$W/status.json" POCKET_GITHUB_GIT_PORT=7380 POCKET_GITHUB_SOCKET=/run/pocket-broker/gh.sock
POCKET_GITHUB_AGENT_USER="$(id -un)"
# shellcheck source=/dev/null  # host/lib/githubmode.sh
source "$REPO/host/lib/githubmode.sh"
github_mode_settings

status_json() {   # $1 probe ok, $2 Alter der Probe in s, $3 Rotation
  local at=$(( $(date +%s) - $2 ))
  printf '{"vault":"ready","locked":false,"github":{"enabled":true,"token":true,"repos":2,"open_requests":0,"rotation":"%s","probe":{"ok":%s,"at":%s}}}\n' "$3" "$1" "$at" > "$W/status.json"
}
snap() { (cd "$H" && find . -type f -print0 | sort -z | xargs -0 sha256sum); HOME="$H" git config --global --list; }

# ---------- Abbruch ohne Probe ----------
before="$(snap)"
status_json false 10 alt
check "ohne grüne Probe: Abbruch" '! github_mode_broker'
check "ohne grüne Probe: nichts geändert" '[[ "$(snap)" == "$before" && ! -e $GHM_BACKUP ]]'
status_json true 90000 alt
check "zu alte Probe: Abbruch" '! github_mode_broker'
rm -f "$W/status.json"
check "ohne Broker-Status: Abbruch" '! github_mode_broker'
check "Modus vorher: direkt" '[[ $(github_mode_current) == direkt ]]'
check "direkt ohne Sicherung bei Modus direkt: echte Anmeldung bleibt" 'github_mode_direkt && [[ "$(snap)" == "$before" ]]'

# ---------- Umstellen ----------
status_json true 10 alt
check "Umstellen auf broker" 'github_mode_broker'
check "Modus jetzt: broker" '[[ $(github_mode_current) == broker ]]'
check "hosts.yml nur Platzhalter" '! grep -q "$TOKEN" "$H/.config/gh/hosts.yml" && grep -q "oauth_token: pocket-broker" "$H/.config/gh/hosts.yml"'
check "gh-Konto bleibt" 'grep -q "user: nutzer" "$H/.config/gh/hosts.yml"'
check "http_unix_socket gesetzt, Rest der Konfiguration bleibt" 'grep -q "^http_unix_socket: /run/pocket-broker/gh.sock" "$H/.config/gh/config.yml" && grep -q "^git_protocol: https" "$H/.config/gh/config.yml"'
check "kein Credential-Helper für github.com" '! HOME="$H" git config --global --get-regexp "^credential\." >/dev/null'
check "insteadOf für https und ssh" '[[ $(HOME="$H" git config --global --get-all url.http://127.0.0.1:7380/.insteadof | wc -l) == 3 ]]'
check "git-credentials ohne github.com, Rest bleibt" '! grep -q github.com "$H/.git-credentials" && grep -q example.org "$H/.git-credentials"'
check "Sicherung root-eigen 0600" '[[ $(stat -c %a "$GHM_BACKUP") == 600 ]]'
check "Inventur sauber" 'github_mode_inventory_clean'
if command -v gh >/dev/null; then
  check "echtes gh liest den Platzhalter (kein Token)" '[[ $(GH_TOKEN="" GITHUB_TOKEN="" GH_CONFIG_DIR="$H/.config/gh" gh auth token 2>/dev/null) == pocket-broker ]]'
fi
check "Name der Kennung bleibt" '[[ $(HOME="$H" git config --global user.name) == Rolle ]]'
after="$(snap)"; bak="$(sha256sum "$GHM_BACKUP")"
check "broker erneut: idempotent" 'github_mode_broker && [[ "$(snap)" == "$after" && "$(sha256sum "$GHM_BACKUP")" == "$bak" ]]'
check "Statuszeile" 'github_status_line | grep -q "Modus broker, PAT im Broker, Probe grün" && github_status_line | grep -q ROTATION'

# ---------- Rückweg ----------
check "Rückweg direkt" 'github_mode_direkt'
check "Modus wieder direkt" '[[ $(github_mode_current) == direkt ]]'
check "hosts.yml wie vorher" 'cmp -s "$H/.config/gh/hosts.yml" "$W/original/.config/gh/hosts.yml"'
check "config.yml wie vorher" 'cmp -s "$H/.config/gh/config.yml" "$W/original/.config/gh/config.yml"'
check "git-credentials wie vorher" 'cmp -s "$H/.git-credentials" "$W/original/.git-credentials"'
check "Credential-Helper wie vorher" '[[ "$(HOME="$H" git config --global --get-all credential.https://github.com.helper)" == "$(HOME="$W/original" git config --global --get-all credential.https://github.com.helper)" ]]'
check "kein insteadOf mehr" '! HOME="$H" git config --global --get-all url.http://127.0.0.1:7380/.insteadof >/dev/null'
direkt1="$(snap)"
check "direkt erneut: idempotent" 'github_mode_direkt && [[ "$(snap)" == "$direkt1" ]]'
check "hin und zurück mehrfach" 'github_mode_broker && github_mode_direkt && [[ "$(snap)" == "$direkt1" ]]'

# ---------- Rotation ----------
github_mode_broker
check "Rotation ohne Bestätigung im Broker: abgelehnt" '! github_mode_confirm_rotation && [[ -e $GHM_BACKUP ]]'
status_json true 10 erledigt
check "Rotation bestätigt: Sicherung gelöscht" 'github_mode_confirm_rotation && [[ ! -e $GHM_BACKUP ]]'
check "Rückweg nach Rotation: ohne Token, Hinweis auf gh auth login" 'github_mode_direkt && [[ ! -e $H/.config/gh/hosts.yml ]] && grep -q "gh auth login" "$W/warn.log"'
check "danach kein Token mehr im Home" 'github_mode_inventory_clean'

# ---------- Inventur ----------
out="$(python3 -I "$REPO/host/lib/pocket_github.py" inventur --home "$W/original")"; rc=$?
check "Inventur: Fundorte, Exit 1" '[[ $rc == 1 ]] && grep -q ".config/gh/hosts.yml:4" <<<"$out" && grep -q ".git-credentials:1" <<<"$out"'
check "Inventur: nie der Wert" '! grep -q "$TOKEN" <<<"$out" && ! grep -q TESTWERT <<<"$out"'
check "Inventur: Remotes je Rolle" 'grep -q "bau: owner/projekt" <<<"$out"'
check "Inventur: Credential-Helper erkannt" 'grep -q "Credential-Helper von gh ja" <<<"$out"'

# ---------- Werkzeug ----------
check "pocket-github-mode ohne root: Abbruch" '! POCKET_CONCIERGE_ENV_FILE=/nonexistent bash "$REPO/host/bin/pocket-github-mode" status 2>/dev/null || [[ $EUID == 0 ]]'

if ((fails)); then echo "$fails Fehler"; exit 1; fi
echo "alle Tests grün"
