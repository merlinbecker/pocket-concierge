#!/usr/bin/env bash
# Host-Tests für die Netzgrenze (Spec 064), ohne root und ohne das echte System anzufassen.
# Attrappen für ufw, sshd, tailscale, ip, ss, systemctl und systemd-run; alle Dateien im temporären Ordner.
#   - Vorbedingungen: tailscale0 nicht UP oder Tailscale nicht verbunden → nichts geändert
#   - an: Drop-in, UFW-Regeln, enable, sshd neu geladen; sshd -t oder sshd -T falsch → vollständiger Rückweg
#   - aus: UFW-Dateien und -Zustand exakt wie vorher (vorher aus und vorher an), Drop-in weg bzw. das alte zurück
#   - Totmannschalter: systemd-run mit Frist, bestaetigen stoppt ihn, aus --totmann vermerkt den Grund
#   - öffentliche SSH-Sitzung: ohne --probe abgewiesen
#   - Statuszeile ohne root, pocket-status, setup-host ändert mit Schalter 0 nichts
#
#   bash host/tests/test-netzgrenze.sh

# shellcheck disable=SC2016,SC2034  # Prüfungen als Text für eval; Variablen liest host/lib/netzgrenze.sh
set -uo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(dirname "$(dirname "$HERE")")"
W="$(mktemp -d)"
trap 'rm -rf "$W"' EXIT

fails=0
ok() { printf 'ok   %s\n' "$1"; }
fail() { printf 'FAIL %s\n' "$1"; fails=$((fails + 1)); }
check() { if eval "$2"; then ok "$1"; else fail "$1"; fi; }
command -v jq >/dev/null || { echo "jq fehlt"; exit 1; }

mkdir -p "$W/bin" "$W/etc/ufw" "$W/etc/sshd_config.d" "$W/state"
export POCKET_NETZGRENZE_DIR="$W/var/netzgrenze" POCKET_SSHD_CONFIG_DIR="$W/etc/sshd_config.d"
export POCKET_UFW_ETC="$W/etc/ufw" POCKET_UFW_DEFAULT="$W/etc/default-ufw"
export POCKET_UFW="$W/bin/ufw" POCKET_SSHD="$W/bin/sshd" POCKET_TAILSCALE="$W/bin/tailscale" POCKET_IP="$W/bin/ip"
export POCKET_SS="$W/bin/ss" POCKET_SYSTEMCTL="$W/bin/systemctl" POCKET_SYSTEMD_RUN="$W/bin/systemd-run"
export POCKET_CONCIERGE_ENV_FILE="$W/env" POCKET_NETZGRENZE_ALLOW_USER=1
: > "$W/env"

# ufw: Zustand in ufw.conf (ENABLED), Regeln in user.rules, Vorgaben in default-ufw; Aufrufe in ufw.log
cat > "$W/bin/ufw" <<EOF
#!/usr/bin/env bash
echo "\$*" >> "$W/ufw.log"
[[ -n \${FAKE_UFW_FAIL:-} && "\$*" == *"\$FAKE_UFW_FAIL"* ]] && exit 1
case "\$1" in
  status) if grep -qx ENABLED=yes "$W/etc/ufw/ufw.conf"; then echo "Status: active"; cat "$W/etc/ufw/user.rules"; else echo "Status: inactive"; fi ;;
  --force) if [[ \$2 == enable ]]; then sed -i 's/^ENABLED=.*/ENABLED=yes/' "$W/etc/ufw/ufw.conf"; else sed -i 's/^ENABLED=.*/ENABLED=no/' "$W/etc/ufw/ufw.conf"; fi ;;
  default) chain=INPUT; [[ \$3 == outgoing ]] && chain=OUTPUT
    sed -i "s/^DEFAULT_\${chain}_POLICY=.*/DEFAULT_\${chain}_POLICY=\"\${2^^}\"/" "$W/etc/default-ufw" ;;
  allow) echo "ALLOW \${*:2}" >> "$W/etc/ufw/user.rules" ;;
  delete) grep -vxF "ALLOW \${*:3}" "$W/etc/ufw/user.rules" > "$W/ufw.tmp"; cat "$W/ufw.tmp" > "$W/etc/ufw/user.rules" ;;
  reload) ;;
esac
exit 0
EOF
# sshd: -t gelingt (FAKE_SSHD_T=1 → Fehler); -T zeigt die Werte des Drop-ins, außer FAKE_SSHD_ROOT ist gesetzt
cat > "$W/bin/sshd" <<EOF
#!/usr/bin/env bash
echo "\$*" >> "$W/sshd.log"
if [[ \$1 == -t ]]; then exit \${FAKE_SSHD_T:-0}; fi
if [[ -e "$W/etc/sshd_config.d/00-pocket-netzgrenze.conf" ]]; then
  echo "permitrootlogin \${FAKE_SSHD_ROOT:-no}"; echo "passwordauthentication no"; echo "kbdinteractiveauthentication no"
else
  echo "permitrootlogin yes"; echo "passwordauthentication no"; echo "kbdinteractiveauthentication no"
fi
EOF
cat > "$W/bin/tailscale" <<EOF
#!/usr/bin/env bash
case "\$1 \${2:-}" in
  "status --json") echo "{\"BackendState\": \"\${FAKE_TS_STATE:-Running}\"}" ;;
  "ip -4") [[ \${FAKE_TS_STATE:-Running} == Running ]] && echo 100.64.0.7 ;;
  "debug prefs") echo '{"RunSSH": true}' ;;
esac
EOF
cat > "$W/bin/ip" <<EOF
#!/usr/bin/env bash
[[ \${FAKE_TS_IF:-up} == fehlt ]] && exit 1
if [[ \${FAKE_TS_IF:-up} == up ]]; then flags="POINTOPOINT,MULTICAST,NOARP,UP,LOWER_UP"; else flags="POINTOPOINT,MULTICAST,NOARP"; fi
echo "5: tailscale0: <\$flags> mtu 1280 qdisc fq_codel state UNKNOWN mode DEFAULT"
EOF
# ss: Sitzungen aus FAKE_SS (Zeilen "lokal gegenstelle")
cat > "$W/bin/ss" <<EOF
#!/usr/bin/env bash
printf '%s\n' "\${FAKE_SS:-}" | while read -r l p; do [[ -n \$l ]] && echo "0 0 \$l \$p"; done
EOF
cat > "$W/bin/systemctl" <<EOF
#!/usr/bin/env bash
echo "\$*" >> "$W/systemctl.log"
if [[ \$1 == is-active ]]; then [[ -e "$W/state/timer" ]]; exit; fi
if [[ \$1 == stop && \$2 == pocket-netzgrenze-probe.timer ]]; then rm -f "$W/state/timer"; fi
exit 0
EOF
cat > "$W/bin/systemd-run" <<EOF
#!/usr/bin/env bash
echo "\$*" >> "$W/systemd-run.log"
[[ \${FAKE_RUN_FAIL:-0} == 1 ]] && exit 1
touch "$W/state/timer"
EOF
chmod 755 "$W"/bin/*

reset_ufw() { # <enabled yes|no>
  printf 'ENABLED=%s\nLOGLEVEL=low\n' "$1" > "$W/etc/ufw/ufw.conf"
  printf 'ALLOW 22/tcp\n' > "$W/etc/ufw/user.rules"
  printf '### leer\n' > "$W/etc/ufw/user6.rules"
  printf 'IPV6=yes\nDEFAULT_INPUT_POLICY="ACCEPT"\nDEFAULT_OUTPUT_POLICY="ACCEPT"\n' > "$W/etc/default-ufw"
  rm -rf "$W/orig"; mkdir -p "$W/orig"
  cp -p "$W/etc/ufw/"* "$W/etc/default-ufw" "$W/orig/"
  rm -f "$W/etc/sshd_config.d/00-pocket-netzgrenze.conf" "$W"/*.log "$W/state/timer"
  rm -rf "$POCKET_NETZGRENZE_DIR"
}
same_as_orig() {
  local f
  for f in ufw.conf user.rules user6.rules; do cmp -s "$W/orig/$f" "$W/etc/ufw/$f" || return 1; done
  cmp -s "$W/orig/default-ufw" "$W/etc/default-ufw"
}
ng() { bash "$REPO/host/bin/pocket-netzgrenze" "$@" > "$W/out" 2>&1; }
DROPIN="$W/etc/sshd_config.d/00-pocket-netzgrenze.conf"

log() { :; }
warn() { :; }
# shellcheck source=/dev/null  # host/lib/netzgrenze.sh
source "$REPO/host/lib/netzgrenze.sh"
netzgrenze_settings

echo "## Adressen"
for a in 100.64.0.1 100.127.255.254 fd7a:115c:a1e0::1 127.0.0.1 '[::1]'; do check "Tailnet/Loopback: $a" 'netzgrenze_tailnet_addr "$a"'; done
for a in 100.63.0.1 100.128.0.1 203.0.113.5 2001:db8::1; do check "öffentlich: $a" '! netzgrenze_tailnet_addr "$a"'; done

echo "## Drop-in"
check "Drop-in: drei Einstellungen, Name beginnt mit 00-" 'netzgrenze_dropin_content | grep -qx "PermitRootLogin no" && netzgrenze_dropin_content | grep -qx "PasswordAuthentication no" && netzgrenze_dropin_content | grep -qx "KbdInteractiveAuthentication no" && [[ $(basename "$NETZ_DROPIN") == 00-* ]]'
check "00- sortiert vor 50-cloud-init.conf" '[[ $(printf "%s\n" 50-cloud-init.conf "$(basename "$NETZ_DROPIN")" | LC_ALL=C sort | head -1) == 00-pocket-netzgrenze.conf ]]'

echo "## Vorbedingungen"
reset_ufw no
check "tailscale0 nicht UP: an abgewiesen, nichts geändert" '! FAKE_TS_IF=down ng an && grep -q "nicht UP" "$W/out" && same_as_orig && [[ ! -e $DROPIN && ! -e $W/ufw.log ]]'
check "tailscale0 fehlt: an abgewiesen" '! FAKE_TS_IF=fehlt ng an && grep -q "fehlt" "$W/out" && same_as_orig'
check "Tailscale nicht verbunden: an abgewiesen" '! FAKE_TS_STATE=NeedsLogin ng an && grep -q "nicht verbunden" "$W/out" && same_as_orig && [[ ! -e $POCKET_NETZGRENZE_DIR/backup ]]'
check "plan ändert nichts und zeigt die Regeln" 'ng plan && grep -q "ufw allow in on tailscale0" "$W/out" && grep -q "PermitRootLogin no" "$W/out" && same_as_orig && [[ ! -e $W/ufw.log ]]'
check "öffentliche SSH-Sitzung ohne --probe: abgewiesen" '! FAKE_SS="203.0.113.5:22 198.51.100.9:50000" ng an && grep -q "öffentliche Netz" "$W/out" && same_as_orig && [[ ! -e $DROPIN ]]'
check "SSH-Sitzung im Tailnet stört nicht (plan ohne ACHTUNG)" 'FAKE_SS="100.64.0.7:22 100.100.1.2:50000" ng plan && ! grep -q ACHTUNG "$W/out"'
check "--probe außerhalb 60–3600 abgewiesen" '! ng an --probe 5 && ! ng an --probe abc && same_as_orig'

echo "## an und aus (UFW vorher inaktiv)"
reset_ufw no
check "an gelingt" 'ng an'
check "Drop-in liegt" '[[ -e $DROPIN ]] && grep -qx "PermitRootLogin no" "$DROPIN"'
check "sshd -t und -T geprüft, dann neu geladen" 'grep -qx -- "-t" "$W/sshd.log" && grep -qx -- "-T" "$W/sshd.log" && grep -q "try-reload-or-restart ssh.service" "$W/systemctl.log"'
check "UFW: deny incoming, allow outgoing" 'grep -q "DEFAULT_INPUT_POLICY=\"DENY\"" "$W/etc/default-ufw" && grep -q "DEFAULT_OUTPUT_POLICY=\"ALLOW\"" "$W/etc/default-ufw"'
check "UFW: tailscale0 und 41641/udp erlaubt" 'grep -q "^ALLOW in on tailscale0" "$W/etc/ufw/user.rules" && grep -q "^ALLOW 41641/udp" "$W/etc/ufw/user.rules"'
check "UFW: alte Regel 22/tcp entfernt" '! grep -qx "ALLOW 22/tcp" "$W/etc/ufw/user.rules"'
check "UFW aktiv" 'grep -qx ENABLED=yes "$W/etc/ufw/ufw.conf"'
check "Sicherung mit Zustand inaktiv" '[[ $(cat "$POCKET_NETZGRENZE_DIR/backup/ufw-active") == no ]] && cmp -s "$W/orig/user.rules" "$POCKET_NETZGRENZE_DIR/backup/user.rules"'
check "Statuszeile: an" 'netzgrenze_status_line | grep -q "^Netzgrenze: an ("'
check "zweites an: Sicherung bleibt das Original" 'ng an && cmp -s "$W/orig/user.rules" "$POCKET_NETZGRENZE_DIR/backup/user.rules"'
check "status ohne root-Details funktioniert" 'POCKET_NETZGRENZE_ALLOW_USER=0 ng status && grep -q "^Netzgrenze: an" "$W/out" && grep -q "nur mit: sudo" "$W/out"'
check "aus ohne root abgewiesen" '! POCKET_NETZGRENZE_ALLOW_USER=0 ng aus && grep -q "als root" "$W/out"'
: > "$W/ufw.log"
check "aus gelingt" 'ng aus'
check "aus: ufw disable (vorher inaktiv)" 'grep -qx -- "--force disable" "$W/ufw.log"'
check "aus: UFW-Dateien exakt wie vorher" 'same_as_orig'
check "aus: Drop-in weg, sshd neu geladen" '[[ ! -e $DROPIN ]] && [[ $(grep -c "try-reload-or-restart ssh.service" "$W/systemctl.log") -ge 2 ]]'
check "aus: Sicherung beiseitegelegt, Marker weg" '[[ ! -d $POCKET_NETZGRENZE_DIR/backup && ! -e $POCKET_NETZGRENZE_DIR/active ]] && ls -d "$POCKET_NETZGRENZE_DIR"/backup.* >/dev/null 2>&1'
check "Statuszeile: aus" 'netzgrenze_status_line | grep -q "^Netzgrenze: aus"'
check "zweites aus: nichts zu tun, kein Fehler" 'ng aus'

echo "## an und aus (UFW vorher aktiv, eigenes Drop-in vorhanden)"
reset_ufw yes
printf '# altes\nPermitRootLogin prohibit-password\n' > "$DROPIN"
cp -p "$DROPIN" "$W/orig-dropin"
check "an gelingt" 'ng an'
: > "$W/ufw.log"
check "aus gelingt" 'ng aus'
check "aus: kein disable, sondern reload (vorher aktiv)" '! grep -q disable "$W/ufw.log" && grep -qx reload "$W/ufw.log"'
check "aus: UFW-Dateien exakt wie vorher, weiter aktiv" 'same_as_orig && grep -qx ENABLED=yes "$W/etc/ufw/ufw.conf"'
check "aus: früheres Drop-in zurück" 'cmp -s "$W/orig-dropin" "$DROPIN"'

echo "## Fehler unterwegs: vollständiger Rückweg"
reset_ufw no
check "sshd -t schlägt fehl: an abgebrochen" '! FAKE_SSHD_T=1 ng an'
check "danach alles wie vorher" 'same_as_orig && [[ ! -e $DROPIN && ! -e $POCKET_NETZGRENZE_DIR/active ]] && ! grep -q "allow in on" "$W/ufw.log" 2>/dev/null'
reset_ufw no
check "sshd -T zeigt PermitRootLogin yes (frühere Datei gewinnt): an abgebrochen" '! FAKE_SSHD_ROOT=yes ng an && grep -q "sshd -T" "$W/out"'
check "danach alles wie vorher" 'same_as_orig && [[ ! -e $DROPIN && ! -e $POCKET_NETZGRENZE_DIR/active ]]'
reset_ufw no
check "ufw enable schlägt fehl: an abgebrochen" '! FAKE_UFW_FAIL="--force enable" ng an'
check "danach UFW-Dateien und Drop-in wie vorher" 'same_as_orig && [[ ! -e $DROPIN && ! -e $POCKET_NETZGRENZE_DIR/active ]]'

echo "## Totmannschalter"
reset_ufw no
check "an --probe 300 mit öffentlicher Sitzung erlaubt" 'FAKE_SS="203.0.113.5:22 198.51.100.9:50000" ng an --probe 300 && grep -q PROBEZEIT "$W/out"'
check "systemd-run: Timer in 300 s, ruft aus --totmann" 'grep -q -- "--unit=pocket-netzgrenze-probe" "$W/systemd-run.log" && grep -q -- "--on-active=300s" "$W/systemd-run.log" && grep -q "pocket-netzgrenze aus --totmann$" "$W/systemd-run.log"'
check "Statuszeile: Probezeit" 'netzgrenze_status_line | grep -q "PROBEZEIT"'
check "bestaetigen stoppt den Timer, bleibt an" 'ng bestaetigen && [[ ! -e $W/state/timer && ! -e $POCKET_NETZGRENZE_DIR/probe && -e $POCKET_NETZGRENZE_DIR/active ]] && grep -q "stop pocket-netzgrenze-probe.timer" "$W/systemctl.log"'
check "Statuszeile nach bestaetigen: an ohne Probezeit" 'netzgrenze_status_line | grep -q "^Netzgrenze: an (" '
ng aus
reset_ufw no
ng an --probe 120
check "Totmannschalter löst aus: aus --totmann" 'ng aus --totmann && same_as_orig && [[ ! -e $DROPIN ]]'
check "Statuszeile nennt den Totmannschalter" 'netzgrenze_status_line | grep -q "Totmannschalter"'
check "bestaetigen danach: verständliche Meldung" '! ng bestaetigen && grep -q "nicht an" "$W/out"'
reset_ufw no
check "systemd-run schlägt fehl: sofort zurück" '! FAKE_RUN_FAIL=1 ng an --probe 300 && same_as_orig && [[ ! -e $DROPIN && ! -e $POCKET_NETZGRENZE_DIR/active ]]'

echo "## Statuszeile unvollständig"
reset_ufw no
ng an
sed -i 's/^ENABLED=.*/ENABLED=no/' "$W/etc/ufw/ufw.conf"
check "Marker da, UFW aus: unvollständig" 'netzgrenze_status_line | grep -q "unvollständig (UFW nicht aktiv;"'
ng aus

echo "## pocket-status und setup-host"
check "pocket-status zeigt die Zeile Netzgrenze" 'grep -q "netzgrenze_status_line" "$REPO/host/bin/pocket-status"'
check "setup-host schaltet nur mit Schalter 1 ein und nimmt nie zurück" 'grep -q "\[\[ \$NETZGRENZE == 1 && ! -e \$NETZ_ACTIVE \]\]" "$REPO/host/setup-host.sh" && ! grep -q "netzgrenze_revert" "$REPO/host/setup-host.sh"'
POCKET_CONCIERGE_NETZGRENZE=""; netzgrenze_settings
check "Schalter Standard 0" '[[ $NETZGRENZE == 0 ]]'
POCKET_CONCIERGE_NETZGRENZE=ja; netzgrenze_settings
check "ungültiger Schalter gilt als 0" '[[ $NETZGRENZE == 0 ]]'

echo
if ((fails)); then echo "$fails Test(s) fehlgeschlagen"; exit 1; fi
echo "Alle Tests bestanden"
