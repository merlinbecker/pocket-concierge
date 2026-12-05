#!/usr/bin/env bash
# shellcheck disable=SC2016,SC2034  # Prüfungen als Text für eval; Variablen lesen host/lib/drive.sh und broker.sh
# Host-Tests für Google Drive nur lesend (Spec 057), ohne root und ohne Netz, mit Attrappen für curl, systemctl,
# id, useradd und runuser:
#   - rclone: festgelegte Version und SHA-256, falsche Prüfsumme wird nicht installiert, Idempotenz
#   - Schalter POCKET_CONCIERGE_DRIVE: aus = Dienst aus, an = rclone, Kennung, Dienst
#   - broker.env: pocket-drived ist Auslieferungsziel nur mit Schalter
#   - Unit, Statuszeile, Wrapper pocket-drive, Einbindung in setup-host.sh und pocket-status
#
#   bash host/tests/test-drive.sh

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
# curl: -o <ziel> <url>; die URL zeigt auf $W/release/…
cat > "$fake/curl" <<EOS
#!/usr/bin/env bash
out="" url=""
while ((\$#)); do case \$1 in -o) out="\$2"; shift 2 ;; -*) shift ;; *) url="\$1"; shift ;; esac; done
echo "\$url" >> "$W/curl.log"
src="$W/release/\${url#https://downloads.example.invalid/}"
[[ -f \$src ]] || exit 22
cp "\$src" "\$out"
EOS
cat > "$fake/systemctl" <<EOS
#!/usr/bin/env bash
echo "\$*" >> "$W/systemctl.log"
if [[ \$1 == is-active ]]; then [[ -e "$W/active" ]] && { echo active; exit 0; }; echo inactive; exit 3; fi
exit 0
EOS
cat > "$fake/id" <<EOS
#!/usr/bin/env bash
[[ -e "$W/user-exists" ]] && exit 0
exit 1
EOS
cat > "$fake/useradd" <<EOS
#!/usr/bin/env bash
echo "\$*" >> "$W/useradd.log"; touch "$W/user-exists"
EOS
cat > "$fake/runuser" <<'EOS'
#!/usr/bin/env bash
shift 3   # -u <kennung> --
exec "$@"
EOS
chmod +x "$fake"/*
export PATH="$fake:$PATH"

log() { echo "LOG $*" >> "$W/log"; }
warn() { echo "WARN $*" >> "$W/log"; }
REPO_DIR="$REPO"
CONF_DIR="$W/etc"
mkdir -p "$CONF_DIR"
# shellcheck source=/dev/null  # host/lib/drive.sh
source "$REPO/host/lib/drive.sh"

# ---------- Version und Prüfsumme ----------
drive_settings
check "Standard: aus" '[[ $DRIVE_ENABLED == 0 ]]'
check "festgelegte Version" '[[ $RCLONE_VERSION == "$RCLONE_DEFAULT_VERSION" && $RCLONE_DEFAULT_VERSION =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]]'
check "SHA-256 für amd64 und arm64" '[[ $(rclone_expected_sha amd64) =~ ^[0-9a-f]{64}$ && $(rclone_expected_sha arm64) =~ ^[0-9a-f]{64}$ ]]'
check "abweichende Version ohne SHA-256: abgelehnt" '! POCKET_RCLONE_VERSION=9.9.9 bash -c "source \"$REPO/host/lib/drive.sh\"; drive_settings; rclone_expected_sha amd64"'
check "kein latest im Skript (außer Kommentaren)" '! grep -v "^ *#" "$REPO/host/lib/drive.sh" | grep -qiE "latest|current|version\.txt"'

# ---------- Installation mit gefälschtem Release ----------
arch="$(rclone_arch)" || arch=amd64
V=9.9.9
mkdir -p "$W/release/v$V" "$W/build/rclone-v$V-linux-$arch"
printf '#!/bin/sh\necho "rclone v%s"\n' "$V" > "$W/build/rclone-v$V-linux-$arch/rclone"
(cd "$W/build" && python3 -I -c 'import sys, zipfile
with zipfile.ZipFile(sys.argv[1], "w") as z:
    z.write(sys.argv[2])
    z.writestr(sys.argv[3], "Lizenz")' "$W/release/v$V/rclone-v$V-linux-$arch.zip" \
    "rclone-v$V-linux-$arch/rclone" "rclone-v$V-linux-$arch/README.txt")
good="$(sha256sum "$W/release/v$V/rclone-v$V-linux-$arch.zip" | cut -d' ' -f1)"
export POCKET_RCLONE_VERSION=$V POCKET_RCLONE_URL=https://downloads.example.invalid
export POCKET_RCLONE_PREFIX="$W/lib/rclone" POCKET_RCLONE_BIN_LINK="$W/bin/rclone"
mkdir -p "$W/bin"
POCKET_RCLONE_SHA256="$(printf '0%.0s' {1..64})"
export POCKET_RCLONE_SHA256
drive_settings
check "falsche SHA-256: nicht installiert" '! rclone_install && [[ ! -e $W/bin/rclone && ! -e $W/lib/rclone/$V/rclone ]]'
check "falsche SHA-256: Warnung" 'grep -q "SHA-256 von rclone-v$V" "$W/log"'
export POCKET_RCLONE_SHA256="$good"
drive_settings
check "richtige SHA-256: installiert" 'rclone_install && [[ -x $W/lib/rclone/$V/rclone && $(readlink "$W/bin/rclone") == "$W/lib/rclone/$V/rclone" ]]'
check "installiert: ausführbar und lauffähig" '[[ $("$W/bin/rclone") == "rclone v$V" ]]'
check "installiert: Prüfsumme vermerkt" '[[ $(cat "$W/lib/rclone/$V/.sha256") == "$good" ]]'
: > "$W/curl.log"
check "zweiter Lauf: kein Download" 'rclone_install && [[ ! -s $W/curl.log ]]'

# ---------- Schalter ----------
: > "$W/systemctl.log"
unset POCKET_CONCIERGE_DRIVE
drive_apply
check "aus: disable --now" 'grep -q "disable --now pocket-drived.service" "$W/systemctl.log"'
check "aus: keine Kennung angelegt" '[[ ! -e $W/useradd.log ]]'
: > "$W/systemctl.log"
POCKET_CONCIERGE_DRIVE=1 drive_apply
check "an: Kennung pocket-drive als Systemnutzer ohne Login" 'grep -q -- "--system --user-group" "$W/useradd.log" && grep -q "/usr/sbin/nologin pocket-drive" "$W/useradd.log"'
check "an: enable und restart" 'grep -q "enable pocket-drived.service" "$W/systemctl.log" && grep -q "restart pocket-drived.service" "$W/systemctl.log"'
rm -rf "$W/lib/rclone"
: > "$W/systemctl.log"
mv "$W/release/v$V/rclone-v$V-linux-$arch.zip" "$W/rclone.zip"
POCKET_CONCIERGE_DRIVE=1 drive_apply
check "an, rclone fehlt: Dienst aus, Exit 1" '! POCKET_CONCIERGE_DRIVE=1 drive_apply && grep -q "disable --now pocket-drived.service" "$W/systemctl.log"'
mv "$W/rclone.zip" "$W/release/v$V/rclone-v$V-linux-$arch.zip"

# ---------- broker.env ----------
# shellcheck source=/dev/null  # host/lib/broker.sh
source "$REPO/host/lib/broker.sh"
broker_settings
check "Auslieferungsziele ohne Schalter: nur pocket-server" '[[ $(broker_deliver_targets) == pocket-server ]]'
check "mit Schalter: pocket-drived dazu" '[[ $(POCKET_CONCIERGE_DRIVE=1 broker_deliver_targets) == "pocket-server pocket-drived" ]]'
check "eigene Liste mit pocket-drived: kein Doppel" '[[ $(POCKET_CONCIERGE_DRIVE=1 POCKET_CONCIERGE_BROKER_DELIVER=pocket-server,pocket-drived broker_deliver_targets) == "pocket-server,pocket-drived" ]]'
envtext="$(POCKET_CONCIERGE_DRIVE=1 broker_env)"
check "broker.env: PKB_DELIVER_TARGETS mit pocket-drived" '[[ $envtext == *"PKB_DELIVER_TARGETS=pocket-server pocket-drived"* ]]'

# ---------- Unit ----------
u="$REPO/host/systemd/pocket-drived.service"
for d in "User=pocket-drive" "RuntimeDirectory=pocket-drive" "ProtectSystem=strict" "ProtectHome=true" \
         "NoNewPrivileges=true" "CapabilityBoundingSet=" "PrivateDevices=true" "MemorySwapMax=0" "LimitCORE=0" \
         "Environment=PKD_CREDENTIAL=/etc/pocket-concierge/credentials/pocket-drived/drive" \
         "ExecStart=/usr/bin/python3 -I @REPO_DIR@/host/lib/pocket_drived.py serve"; do
  check "pocket-drived.service: $d" 'grep -qx "$d" "$u"'
done
check "pocket-drived.service: kein FUSE, kein Mount" '! grep -v "^#" "$u" | grep -qiE "fuse|allow_other|mount"'
check "pocket-drived.service: keine Zugangsdaten in der Unit" '! grep -qE "TOKEN=|CLIENT_SECRET=" "$u"'

# ---------- Statuszeile ----------
export POCKET_DRIVE_RUN="$W/run"
mkdir -p "$W/run"
out="$(drive_status)"
check "Status: aus und nie benutzt: nichts" '[[ -z $out ]]'
out="$(POCKET_CONCIERGE_DRIVE=1 drive_status)"
check "Status: an, Dienst nicht aktiv" '[[ $out == "Drive:   Dienst inactive (pocket-drived)" ]]'
touch "$W/active"
printf '{"credential":"fehlt","last_fetch":null,"last_error":{"time":0,"message":"Kein Zugang: test"}}\n' > "$W/run/status.json"
out="$(POCKET_CONCIERGE_DRIVE=1 drive_status)"
check "Status: Zugang fehlt und letzter Fehler" '[[ $out == *"Zugang fehlt"* && $out == *"letzter Fehler"*"Kein Zugang: test"* ]]'
printf '{"credential":"ausgeliefert","last_fetch":{"time":0,"identity":"rolle:wissen","bytes":12},"last_error":null}\n' > "$W/run/status.json"
out="$(POCKET_CONCIERGE_DRIVE=1 drive_status)"
check "Status: Zugang ausgeliefert, letzte Abholung" '[[ $out == *"Zugang ausgeliefert"* && $out == *"rolle:wissen, 12 Bytes"* && $out != *Fehler* ]]'

# ---------- Wrapper und Einbindung ----------
out="$(PKD_SOCKET="$W/nix.sock" bash "$REPO/host/bin/pocket-drive" ls 2>&1)"; rc=$?
check "pocket-drive ohne Dienst: Exit 69 mit Hinweis" '[[ $rc == 69 && $out == *"POCKET_CONCIERGE_DRIVE=1"* ]]'
out="$(bash "$REPO/host/bin/pocket-drive" 2>&1)"; rc=$?
check "pocket-drive ohne Befehl: Exit 2" '[[ $rc == 2 ]]'
check "setup-host.sh bindet drive.sh ein und ruft drive_apply" 'grep -q "lib/drive.sh" "$REPO/host/setup-host.sh" && grep -q "^drive_apply" "$REPO/host/setup-host.sh"'
check "pocket-status zeigt Drive" 'grep -q "drive_status" "$REPO/host/bin/pocket-status"'

if ((fails)); then
  printf '\n%d Prüfung(en) fehlgeschlagen.\n' "$fails"
  exit 1
fi
printf '\nAlle Prüfungen bestanden.\n'
