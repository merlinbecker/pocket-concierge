#!/usr/bin/env bash
# shellcheck disable=SC2016,SC2034  # Prüfungen als Text für eval; Variablen liest host/lib/dateien.sh
# Host-Tests für die Ablage für Dateien (Spec 058), ohne root, mit Attrappen für getent, groupadd, usermod,
# id und chown:
#   - Einstellungen: Standardpfad, Grenze, ungültige Werte, Schalter aus
#   - files_apply: Gruppe, Mitgliedschaft, Verzeichnis 2770 mit eingang/ und ergebnisse/, idempotent,
#     Inhalte unberührt, Symlink abgelehnt
#   - Einbindung in setup-host.sh, Units, Frontdoor und pocket-status
#
#   bash host/tests/test-dateien.sh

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
cat > "$fake/getent" <<EOS
#!/usr/bin/env bash
[[ \$1 == group && -e "$W/group-exists" ]] && { echo "pocket-dateien:x:999:"; exit 0; }
exit 2
EOS
cat > "$fake/groupadd" <<EOS
#!/usr/bin/env bash
echo "\$*" >> "$W/groupadd.log"; touch "$W/group-exists"
EOS
cat > "$fake/usermod" <<EOS
#!/usr/bin/env bash
echo "\$*" >> "$W/usermod.log"; touch "$W/member"
EOS
cat > "$fake/id" <<EOS
#!/usr/bin/env bash
if [[ -e "$W/member" ]]; then echo "agent pocket-dateien"; else echo "agent"; fi
EOS
cat > "$fake/chown" <<EOS
#!/usr/bin/env bash
echo "\$*" >> "$W/chown.log"
EOS
chmod +x "$fake"/*
export PATH="$fake:$PATH"

log() { echo "LOG $*" >> "$W/log"; }
warn() { echo "WARN $*" >> "$W/log"; }
# shellcheck source=/dev/null  # host/lib/dateien.sh
source "$REPO/host/lib/dateien.sh"

# ---------- Einstellungen ----------
unset POCKET_CONCIERGE_FILES POCKET_CONCIERGE_FILES_DIR POCKET_CONCIERGE_FILES_MAX_MB
files_settings
check "Standard: an" '[[ $FILES_ENABLED == 1 ]]'
check "Standardpfad /srv/pocket-concierge/dateien" '[[ $FILES_DIR == /srv/pocket-concierge/dateien && $FILES_UNIT_DIR == "$FILES_DIR" ]]'
check "Standardgrenze 200 MB" '[[ $FILES_MAX_MB == 200 ]]'
POCKET_CONCIERGE_FILES_DIR="relativ/../x" POCKET_CONCIERGE_FILES_MAX_MB=abc files_settings
check "ungültiger Pfad und Grenze: Standard mit Warnung" '[[ $FILES_DIR == /srv/pocket-concierge/dateien && $FILES_MAX_MB == 200 ]] && grep -q "FILES_DIR" "$W/log"'
POCKET_CONCIERGE_FILES=0 files_settings
check "Schalter aus: Units ohne Pfad" '[[ $FILES_ENABLED == 0 && -z $FILES_UNIT_DIR ]]'

# ---------- Einrichten ----------
export POCKET_CONCIERGE_FILES_DIR="$W/srv/pocket-concierge/dateien" POCKET_CONCIERGE_FILES_MAX_MB=150
files_apply agent
D="$POCKET_CONCIERGE_FILES_DIR"
check "Gruppe angelegt" 'grep -qx -- "--system pocket-dateien" "$W/groupadd.log"'
check "Agenten-Kennung in der Gruppe" 'grep -qx -- "-a -G pocket-dateien agent" "$W/usermod.log"'
check "Verzeichnis mit eingang/ und ergebnisse/" '[[ -d $D && -d $D/eingang && -d $D/ergebnisse ]]'
check "Modus 2770 (setgid)" '[[ $(stat -c %a "$D") == 2770 && $(stat -c %a "$D/eingang") == 2770 && $(stat -c %a "$D/ergebnisse") == 2770 ]]'
check "Eigentümer agent:pocket-dateien" 'grep -qx "agent:pocket-dateien $D" "$W/chown.log" && ! grep -q -- "-R" "$W/chown.log"'
check "Grenze aus der Konfiguration" '[[ $FILES_MAX_MB == 150 ]]'

echo "inhalt" > "$D/ergebnisse/bericht.md"
chmod 640 "$D/ergebnisse/bericht.md"
: > "$W/groupadd.log"; : > "$W/usermod.log"
files_apply agent
check "zweiter Lauf: keine neue Gruppe, keine neue Mitgliedschaft" '[[ ! -s $W/groupadd.log && ! -s $W/usermod.log ]]'
check "zweiter Lauf: Inhalte unberührt" '[[ $(cat "$D/ergebnisse/bericht.md") == inhalt && $(stat -c %a "$D/ergebnisse/bericht.md") == 640 ]]'

rm -rf "$D/eingang"
ln -s "$W" "$D/eingang"
check "Symlink als Unterordner: abgelehnt" '! files_apply agent && grep -q "Symlink" "$W/log"'
rm -f "$D/eingang"

POCKET_CONCIERGE_FILES=0 POCKET_CONCIERGE_FILES_DIR="$W/aus" files_apply agent
check "Schalter aus: nichts angelegt" '[[ ! -e $W/aus ]]'
check "Status nennt Pfad und Grenze" 'files_status | grep -q "Dateien: $D, 1 Dateien, frei .*, bis 150 MB"'

# ---------- Einbindung ----------
S="$REPO/host/setup-host.sh"
check "setup-host.sh bindet dateien.sh ein" 'grep -q "source \"\$HOST_DIR/lib/dateien.sh\"" "$S"'
check "files_apply vor den Units" '(( $(grep -n "^files_apply" "$S" | cut -d: -f1) < $(grep -n "^# --- 5. systemd" "$S" | cut -d: -f1) ))'
check "Platzhalter in den Units ersetzt" 'grep -q "@FILES_DIR@|\$FILES_UNIT_DIR" "$S" && grep -q "@FILES_MAX_MB@/\$FILES_MAX_MB" "$S"'
check "pocket-server bekommt PDC_FILES_DIR und PDC_FILES_MAX_MB" 'grep -qx "Environment=PDC_FILES_DIR=@FILES_DIR@" "$REPO/host/systemd/pocket-server.service" && grep -qx "Environment=PDC_FILES_MAX_MB=@FILES_MAX_MB@" "$REPO/host/systemd/pocket-server.service"'
check "Rollen bekommen POCKET_FILES_DIR" 'grep -qx "Environment=POCKET_FILES_DIR=@FILES_DIR@" "$REPO/host/systemd/pocket-role@.service"'
check "Frontdoor bekommt die Grenze" 'grep -q -- "--files-max-mb" "$REPO/host/lib/frontdoor.sh"'
check "pocket-status zeigt die Ablage" 'grep -q "files_status" "$REPO/host/bin/pocket-status"'
check "Vorlagen nennen die Ablage" '[[ $(grep -l "POCKET_FILES_DIR" "$REPO"/host/templates/*/CLAUDE.md | wc -l) -eq 4 ]]'

# Frontdoor: Grenze aus pocket-concierge.env, aus mit POCKET_CONCIERGE_FILES=0
fd_grenze() {
  bash -c 'log() { :; }; warn() { :; }; USER_HOME=/tmp; CONF_DIR=/tmp; source "$1/host/lib/frontdoor.sh"; frontdoor_settings; echo "$FRONTDOOR_FILES_MAX_MB"' _ "$REPO"
}
check "Frontdoor: Standard 200" '[[ $(env -u POCKET_CONCIERGE_FILES_MAX_MB -u POCKET_CONCIERGE_FILES bash -c "$(declare -f fd_grenze); REPO=$REPO; fd_grenze") == 200 ]]'
check "Frontdoor: aus mit POCKET_CONCIERGE_FILES=0" '[[ $(POCKET_CONCIERGE_FILES=0 bash -c "$(declare -f fd_grenze); REPO=$REPO; fd_grenze") == 0 ]]'

if ((fails)); then
  echo "$fails Prüfung(en) fehlgeschlagen"
  exit 1
fi
echo "alle Prüfungen bestanden"
