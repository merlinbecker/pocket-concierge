#!/usr/bin/env bash
# Test für den Bilderrahmen-Upload (Spec 020) auf dem Host: Unit, Ein/Aus in setup-host.sh (host/lib/framepush.sh)
# mit einer Attrappe für systemctl, Statuszeile für pocket-status. Kein root, kein Broker, kein Netz.
#
#   bash host/tests/test-frame-push.sh
# Prüfungen stehen in einfachen Anführungszeichen (eval in check), log/warn und Variablen liest framepush.sh.
# shellcheck disable=SC2016,SC2034,SC2329

set -uo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(cd "$HERE/../.." && pwd)"
W="$(mktemp -d)"
trap 'rm -rf "$W"' EXIT

fails=0
ok() { printf 'ok   %s\n' "$1"; }
fail() { printf 'FAIL %s\n' "$1"; fails=$((fails + 1)); }
check() { if eval "$2"; then ok "$1"; else fail "$1"; fi; }

unit="$REPO/host/systemd/pocket-frame-push.service"

# --- Unit ---
check "Unit: eigener Dienst unter system.slice (Identität dienst:pocket-frame-push)" \
  '[[ $(basename "$unit") == pocket-frame-push.service ]] && ! grep -q "^Slice=" "$unit"'
check "Unit: Dauerläufer als Pocket-Benutzer mit Python der Server-Venv" \
  'grep -q "^Type=simple" "$unit" && grep -q "^User=@USER@" "$unit" &&
   grep -qx "ExecStart=@REPO_DIR@/server/.venv/bin/python @REPO_DIR@/server/framepush.py run" "$unit"'
check "Unit: Konfiguration aus pocket-concierge.env, Zeitzone aus remind.env" \
  'grep -qx "EnvironmentFile=/etc/pocket-concierge/pocket-concierge.env" "$unit" &&
   grep -qx "EnvironmentFile=-/etc/pocket-concierge/remind.env" "$unit"'
check "Unit: Datenbank des Servers, PATH mit pocket-secret und pocket-inbox" \
  'grep -qx "Environment=PDC_DATA=@USER_HOME@/.local/share/pocket-concierge/server" "$unit" &&
   grep -qx "Environment=PATH=/usr/local/bin:/usr/bin:/bin" "$unit"'
check "Unit: Neustart nur bei Fehler, NoNewPrivileges, kein Token" \
  'grep -qx "Restart=on-failure" "$unit" && grep -qx "NoNewPrivileges=true" "$unit" &&
   ! grep -qiE "token=|bearer|secret=" "$unit"'
check "setup-host.sh schaltet nur über frame_push_apply (Standard aus, Spec 023: außer PicPak-Upload im Kartenverteiler)" \
  '! grep -q "enable.*pocket-frame-push" "$REPO/host/setup-host.sh" && grep -qE "^(if karten_frame_push_wanted; then )?frame_push_apply" "$REPO/host/setup-host.sh"'

if command -v systemd-analyze >/dev/null 2>&1; then
  mkdir -p "$W/units"
  sed -e "s|@REPO_DIR@|$REPO|g" -e "s|@USER_HOME@|$W|g" -e "s|@USER@|$(id -un)|g" "$unit" > "$W/units/pocket-frame-push.service"
  out="$(SYSTEMD_LOG_LEVEL=err systemd-analyze verify --man=no "$W/units/pocket-frame-push.service" 2>&1 |
         grep -v 'is not executable\|No such file\|pocket-concierge.env' || true)"
  if [[ -z $out ]]; then ok "systemd-analyze verify"; else fail "systemd-analyze verify: $out"; fi
fi

# --- Ein/Aus ---
mkdir -p "$W/bin" "$W/repo/server/.venv/bin"
cat > "$W/bin/systemctl" <<FAKE
#!/usr/bin/env bash
echo "systemctl \$*" >> "$W/calls"
[[ \$1 == is-active ]] && echo active
exit 0
FAKE
chmod +x "$W/bin/systemctl"
export PATH="$W/bin:$PATH"

apply() {
  : > "$W/calls"
  (
    log() { printf 'LOG %s\n' "$*"; }
    warn() { printf 'WARN %s\n' "$*"; }
    REPO_DIR="$1"
    POCKET_CONCIERGE_FRAME_PUSH="$2"
    # shellcheck source=/dev/null
    source "$REPO/host/lib/framepush.sh"
    frame_push_apply
  ) > "$W/out" 2>&1
}

apply "$W/repo" ""
check "Aus (Standard): disable --now, kein Start" \
  'grep -qx "systemctl disable --now pocket-frame-push.service" "$W/calls" && ! grep -q "restart\|enable pocket" "$W/calls" &&
   grep -q "aus" "$W/out"'
apply "$W/repo" " , "
check "Nur Trenner gilt als aus" 'grep -q "disable --now" "$W/calls"'
apply "$W/repo" "rahmen-beispiel"
check "Ohne Server-Venv: Warnung, kein Start" \
  'grep -q "WARN.*Python-Umgebung" "$W/out" && ! grep -q "restart" "$W/calls"'
printf '#!/bin/sh\n' > "$W/repo/server/.venv/bin/python"
chmod +x "$W/repo/server/.venv/bin/python"
apply "$W/repo" "rahmen-beispiel rahmen-zwei:picpak"
check "An: enable und restart, Hinweis auf die Identität" \
  'grep -qx "systemctl enable pocket-frame-push.service" "$W/calls" &&
   grep -qx "systemctl restart pocket-frame-push.service" "$W/calls" && grep -q "dienst:pocket-frame-push" "$W/out"'

# --- Statuszeile ---
PY="${POCKET_FRAME_PUSH_PYTHON:-python3}"
mkdir -p "$W/home/.local/state/pocket-concierge"
now="$(date +%s)"
cat > "$W/home/.local/state/pocket-concierge/frame-push.json" <<STATE
{"version": 1, "frames": {"rahmen-beispiel": {"hash": "abc", "card": "heute-2026-12-01#5",
 "last_success": $now, "last_attempt": $now, "last_result": "ok HTTP 200", "next": $((now + 3600))}}}
STATE
status() {
  (
    # shellcheck source=/dev/null
    source "$REPO/host/lib/framepush.sh"
    frame_push_status "$REPO" env HOME="$W/home" POCKET_CONCIERGE_FRAME_PUSH="$1" POCKET_CONCIERGE_TZ=UTC "$PY"
  )
}
out="$(status rahmen-beispiel)"
check "Status: Dienst und je Rahmen letzter Upload, Ergebnis, nächster geplant" \
  '[[ $out == *"Bilderrahmen: Dienst active (dienst:pocket-frame-push)"* && $out == *"rahmen-beispiel (picpak-400x300): letzter Upload"* &&
     $out == *"heute-2026-12-01"* && $out == *"Ergebnis ok HTTP 200"* && $out == *"nächster geplant"* ]]'
out="$(status "")"
check "Status: aus, wenn nicht konfiguriert" '[[ $out == "Bilderrahmen: aus"* && $out != *Dienst* ]]'
rm "$W/home/.local/state/pocket-concierge/frame-push.json"
out="$(status "")"
check "Status: nichts, wenn nie benutzt" '[[ -z $out ]]'
check "pocket-status bindet den Status ein" 'grep -q "frame_push_status" "$REPO/host/bin/pocket-status"'

if ((fails)); then
  printf '\n%d Fehler\n' "$fails"
  exit 1
fi
printf '\nAlle Tests bestanden.\n'
