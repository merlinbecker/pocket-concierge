#!/usr/bin/env bash
# shellcheck disable=SC2016  # Prüfungen als Text für eval
# Host-Test für den Rückbau von Google Drive (Spec 057, zurückgebaut mit Spec 058), ohne root, mit Attrappen
# für systemctl, id, userdel, getent und groupdel: Reste werden entfernt, ein zweiter Lauf tut nichts, fremde
# Dateien bleiben.
#
#   bash host/tests/test-rueckbau.sh

set -uo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(dirname "$(dirname "$HERE")")"
W="$(mktemp -d)"
trap 'rm -rf "$W"' EXIT

fails=0
ok() { printf 'ok   %s\n' "$1"; }
fail() { printf 'FAIL %s\n' "$1"; fails=$((fails + 1)); }
check() { if eval "$2"; then ok "$1"; else fail "$1"; fi; }

fake="$W/fake"
mkdir -p "$fake"
cat > "$fake/systemctl" <<EOS
#!/usr/bin/env bash
echo "\$*" >> "$W/systemctl.log"
[[ \$1 == is-active ]] && exit 3
exit 0
EOS
cat > "$fake/id" <<EOS
#!/usr/bin/env bash
[[ -e "$W/user" ]] && exit 0
exit 1
EOS
cat > "$fake/userdel" <<EOS
#!/usr/bin/env bash
echo "\$*" >> "$W/userdel.log"; rm -f "$W/user"
EOS
cat > "$fake/getent" <<'EOS'
#!/usr/bin/env bash
exit 2
EOS
cat > "$fake/groupdel" <<'EOS'
#!/usr/bin/env bash
exit 0
EOS
chmod +x "$fake"/*
export PATH="$fake:$PATH"

log() { echo "LOG $*" >> "$W/log"; }
warn() { echo "WARN $*" >> "$W/log"; }
export POCKET_SYSTEMD_DIR="$W/systemd" POCKET_BIN_DIR="$W/bin" POCKET_RCLONE_PREFIX="$W/lib/rclone" \
  POCKET_CREDENTIALS_DIR="$W/credentials" POCKET_DRIVE_RUN="$W/run/pocket-drive"
mkdir -p "$W/systemd" "$W/bin" "$W/lib/rclone/1.76.0" "$W/credentials/pocket-drived" "$W/credentials/pocket-server" \
  "$W/run/pocket-drive" "$W/repo/host/bin"
echo "[Unit]" > "$W/systemd/pocket-drived.service"
echo "#!/bin/sh" > "$W/lib/rclone/1.76.0/rclone"
ln -s "$W/lib/rclone/1.76.0/rclone" "$W/bin/rclone"
ln -s "$W/repo/host/bin/pocket-drive" "$W/bin/pocket-drive"
ln -s "$W/repo/host/bin/pocket-status" "$W/bin/pocket-status"
echo "TOKEN=x" > "$W/credentials/pocket-drived/drive"
echo "x" > "$W/credentials/pocket-server/github-oauth"
touch "$W/user"

# shellcheck source=/dev/null  # host/lib/rueckbau.sh
source "$REPO/host/lib/rueckbau.sh"
drive_remnants_cleanup
check "Dienst angehalten und deaktiviert" 'grep -q "disable --now pocket-drived.service" "$W/systemctl.log"'
check "Unit entfernt, daemon-reload" '[[ ! -e $W/systemd/pocket-drived.service ]] && grep -q daemon-reload "$W/systemctl.log"'
check "rclone und Link entfernt" '[[ ! -e $W/lib/rclone && ! -L $W/bin/rclone ]]'
check "Befehl pocket-drive entfernt, andere Links bleiben" '[[ ! -L $W/bin/pocket-drive && -L $W/bin/pocket-status ]]'
check "Credential-Datei entfernt, andere bleiben" '[[ ! -e $W/credentials/pocket-drived && -e $W/credentials/pocket-server/github-oauth ]]'
check "Laufzeitverzeichnis entfernt" '[[ ! -e $W/run/pocket-drive ]]'
check "Kennung entfernt" 'grep -qx "pocket-drive" "$W/userdel.log"'
check "Meldung im Protokoll" 'grep -q "Rückbau Google Drive" "$W/log"'

: > "$W/log"; : > "$W/systemctl.log"
drive_remnants_cleanup
check "zweiter Lauf: nichts zu tun, keine Meldung" '[[ ! -s $W/log ]] && ! grep -q disable "$W/systemctl.log"'

# Fremdes rclone (nicht aus host/lib/drive.sh) bleibt
mkdir -p "$W/anders"; echo "#!/bin/sh" > "$W/anders/rclone"; ln -s "$W/anders/rclone" "$W/bin/rclone"
drive_remnants_cleanup
check "fremdes rclone bleibt" '[[ -L $W/bin/rclone ]]'

check "setup-host.sh ruft den Rückbau" 'grep -q "^drive_remnants_cleanup" "$REPO/host/setup-host.sh"'
check "keine Reste von Spec 057 im Host-Teil" '! grep -rqE "pocket_drived|drive\.sh|drive_apply|pocket-drived\.service" "$REPO/host/setup-host.sh" "$REPO/host/bin" "$REPO/host/systemd" "$REPO/host/lib/broker.sh"'

if ((fails)); then
  echo "$fails Prüfung(en) fehlgeschlagen"
  exit 1
fi
echo "alle Prüfungen bestanden"
