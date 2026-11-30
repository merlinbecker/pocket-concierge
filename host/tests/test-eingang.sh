#!/usr/bin/env bash
# shellcheck disable=SC2034,SC2016  # out und rc liest check() per eval (Ausdrücke bewusst in einfachen Anführungszeichen)
# Test für den Host-Teil der Eingangs-Queue (Spec 024) mit Attrappen für systemctl und die CLI:
# Ein/Aus (POCKET_CONCIERGE_EINGANG), Schalter pocket-eingang-mode mit Probe und Rückweg, Units, Wrapper,
# setup-host.sh stellt den Schalter nie um.
#
#   bash host/tests/test-eingang.sh

set -uo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(dirname "$(dirname "$HERE")")"
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT

fails=0
ok() { printf 'ok   %s\n' "$1"; }
fail() { printf 'FAIL %s\n' "$1"; fails=$((fails + 1)); }
check() { if eval "$2"; then ok "$1"; else fail "$1"; fi; }

fake="$WORK/fake"
mkdir -p "$fake"
cat > "$fake/systemctl" <<EOS
#!/usr/bin/env bash
echo "\$*" >> "$WORK/systemctl.log"
if [[ \$1 == is-active ]]; then [[ -e "$WORK/active" ]] && { echo active; exit 0; }; echo inactive; exit 3; fi
exit 0
EOS
cat > "$fake/python-client" <<EOS
#!/usr/bin/env bash
echo "\$*" >> "$WORK/client.log"
[[ -e "$WORK/probe-ok" ]] && { echo "Eingangs-Queue: 0 wartend"; exit 0; }
exit 69
EOS
chmod +x "$fake/systemctl" "$fake/python-client"
export PATH="$fake:$PATH"

log() { echo "LOG $*" >> "$WORK/log"; }
warn() { echo "WARN $*" >> "$WORK/log"; }
REPO_DIR="$WORK/repo"
mkdir -p "$REPO_DIR/server/.venv/bin"
printf '#!/bin/sh\n' > "$REPO_DIR/server/.venv/bin/python"
chmod +x "$REPO_DIR/server/.venv/bin/python"
export POCKET_EINGANG_CONF_DIR="$WORK/etc" POCKET_EINGANG_MODE_FILE="$WORK/etc/eingang-mode.env"
export POCKET_EINGANG_PYTHON="$fake/python-client"
# shellcheck source=/dev/null
source "$ROOT/host/lib/eingang.sh"

# Ein/Aus
: > "$WORK/systemctl.log"
unset POCKET_CONCIERGE_EINGANG
eingang_apply
check "Standard: Dienst an" 'grep -q "restart pocket-eingang.service" "$WORK/systemctl.log"'
check "Standard: Schalter inbox" '[[ $(eingang_mode) == inbox ]]'
check "eingang_apply schreibt keinen Schalter" '[[ ! -e $POCKET_EINGANG_MODE_FILE ]]'
: > "$WORK/systemctl.log"
POCKET_CONCIERGE_EINGANG=0 eingang_apply
check "aus: disable --now" 'grep -q "disable --now pocket-eingang.service" "$WORK/systemctl.log"'

# Schalter
mode_cmd() { POCKET_EINGANG_MODE_ROOT_OK=1 POCKET_CONCIERGE_ENV_FILE="$WORK/none.env" bash "$ROOT/host/bin/pocket-eingang-mode" "$@"; }
out="$(mode_cmd status 2>&1)"
check "status: inbox" '[[ $out == *"Geräte-Eingänge: inbox"* ]]'
: > "$WORK/systemctl.log"
out="$(mode_cmd queue 2>&1)"; rc=$?
check "queue ohne laufenden Dienst: Exit 1" '[[ $rc == 1 ]]'
check "queue ohne Dienst: Schalter unverändert" '[[ ! -e $POCKET_EINGANG_MODE_FILE ]]'
check "queue ohne Dienst: pocket-server nicht neu" '! grep -q "try-restart pocket-server" "$WORK/systemctl.log"'
touch "$WORK/active"
out="$(mode_cmd queue 2>&1)"; rc=$?
check "queue mit Dienst, Probe scheitert: Exit 1" '[[ $rc == 1 && ! -e $POCKET_EINGANG_MODE_FILE ]]'
touch "$WORK/probe-ok"
out="$(mode_cmd queue 2>&1)"; rc=$?
check "queue mit Probe: Exit 0" '[[ $rc == 0 ]]'
check "queue: Schalter geschrieben" 'grep -qx "PDC_EINGANG_MODE=queue" "$POCKET_EINGANG_MODE_FILE"'
check "queue: pocket-server neu gestartet" 'grep -q "try-restart pocket-server.service" "$WORK/systemctl.log"'
check "queue: Rückweg genannt" '[[ $out == *"sudo pocket-eingang-mode inbox"* ]]'
check "eingang_mode liest queue" '[[ $(eingang_mode) == queue ]]'
out="$(mode_cmd inbox 2>&1)"; rc=$?
check "inbox: Rückweg" '[[ $rc == 0 ]] && grep -qx "PDC_EINGANG_MODE=inbox" "$POCKET_EINGANG_MODE_FILE"'
echo 'PDC_EINGANG_MODE=quatsch' > "$POCKET_EINGANG_MODE_FILE"
check "Unbekanntes gilt als inbox" '[[ $(eingang_mode) == inbox ]]'
out="$(POCKET_CONCIERGE_ENV_FILE="$WORK/none.env" bash "$ROOT/host/bin/pocket-eingang-mode" queue 2>&1)"; rc=$?
check "ohne root: Exit 1" '[[ $rc == 1 && $out == *"Bitte als root"* ]]'

# Units und setup-host.sh
check "Unit pocket-eingang: Laufzeitordner und Daten" 'grep -q "^RuntimeDirectory=pocket-eingang" "$ROOT/host/systemd/pocket-eingang.service" && grep -q "PQE_DATA=@USER_HOME@" "$ROOT/host/systemd/pocket-eingang.service"'
check "pocket-server liest den Schalter" 'grep -q "EnvironmentFile=-/etc/pocket-concierge/eingang-mode.env" "$ROOT/host/systemd/pocket-server.service"'
check "setup-host.sh schaltet nie um" '! grep -q "eingang_mode_set\|eingang-mode.env" "$ROOT/host/setup-host.sh"'
check "setup-host.sh startet den Dienst" 'grep -q "^eingang_apply" "$ROOT/host/setup-host.sh"'

# Wrapper rufen die CLI (ohne Dienst: Exit 69)
PQE_ROLE_SOCKET="$WORK/fehlt.sock" POCKET_EINGANG_PYTHON=python3 bash "$ROOT/host/bin/pocket-queue" status >/dev/null 2>&1; rc=$?
check "pocket-queue ohne Dienst: Exit 69" '[[ $rc == 69 ]]'
PQE_ROLE_SOCKET="$WORK/fehlt.sock" POCKET_EINGANG_PYTHON=python3 bash "$ROOT/host/bin/pocket-ausgang" kurz >/dev/null 2>&1; rc=$?
check "pocket-ausgang ohne Dienst: Exit 69" '[[ $rc == 69 ]]'

# Statuszeilen
touch "$WORK/active"
out="$(eingang_status "$REPO_DIR" "$fake/python-client")"
check "Status: Dienst und Modus" '[[ $out == *"Eingangs-Queue: Dienst active, Geräte-Eingänge inbox"* ]]'

if ((fails)); then echo "$fails Fehler"; exit 1; fi
echo "Alle Tests bestanden"
