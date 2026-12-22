#!/usr/bin/env bash
# Host-Tests für die Härtung H1 (Spec 016), ohne root:
#   - sudoers der Agenten- und Admin-Kennung: visudo -c, keine Platzhalter, feste Argumente, nur bekannte Rollen
#   - Vorbedingungen: ohne Admin-Kennung keine Aktivierung und keine Änderung; mit allen Vorbedingungen aktiv
#   - allgemeines sudo auskommentieren (Sicherung) und Rückweg
#   - pocket-restart: nur feste Ziele, keine Leerzeichen-Tricks
#   - pocket-update: Positivliste, Freigabe über pocket-priv (Attrappe), --apply nur ohne sudo, Schalter 0 wie bisher
#   - Schalter 0: broker.env und Frontdoor-Unit unverändert
#
#   bash host/tests/test-hardening.sh

# shellcheck disable=SC2016,SC2034,SC2119,SC2120  # Prüfungen als Text für eval; Variablen lesen die Bibliotheken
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
VISUDO_BIN="$(command -v visudo || echo /usr/sbin/visudo)"
[[ -x $VISUDO_BIN ]] || { echo "visudo fehlt (Paket sudo)"; exit 1; }

ME="$(id -un)"
CONF_DIR="$W/etc"
mkdir -p "$CONF_DIR" "$W/sudoers.d" "$W/bin"
export POCKET_SUDOERS_DIR="$W/sudoers.d" POCKET_HARDENING_DIR="$W/etc/hardening" POCKET_VISUDO="$VISUDO_BIN"
export POCKET_SUDO="$W/bin/fake-sudo" POCKET_BROKER_STATUS="$W/status.json"
# sudo -l -U: Admin hat ALL, Agent laut Datei
cat > "$W/bin/fake-sudo" <<EOF
#!/usr/bin/env bash
user="\${4:-}"
if [[ \$user == admin-test ]]; then echo "    (ALL : ALL) NOPASSWD: ALL"; exit 0; fi
if grep -qs "^\$user ALL=(ALL) NOPASSWD:ALL" "$W/sudoers.d/90-cloud-init-users"; then echo "    (ALL) NOPASSWD: ALL"; fi
echo "    (root) NOPASSWD: /usr/local/bin/pocket-update \"\""
EOF
cat > "$W/bin/systemctl" <<EOF
#!/usr/bin/env bash
echo "\$*" >> "$W/systemctl.log"
EOF
chmod 755 "$W/bin/fake-sudo" "$W/bin/systemctl"
PATH="$W/bin:$PATH"

# shellcheck source=/dev/null  # host/lib/hardening.sh
source "$REPO/host/lib/hardening.sh"

echo "## sudoers"
POCKET_CONCIERGE_USER=agent POCKET_CONCIERGE_HARDENING=1
hardening_settings
hardening_sudoers_agent agent "concierge bauen 'x;y' Böse" > "$W/agent.sudoers"
hardening_sudoers_admin admin-test > "$W/admin.sudoers"
check "Allowlist besteht visudo -c" '"$VISUDO_BIN" -cq -f "$W/agent.sudoers"'
check "Admin-Datei besteht visudo -c" '"$VISUDO_BIN" -cq -f "$W/admin.sudoers"'
check "keine Platzhalter (*, ?, [) in den Befehlen" '! grep -v "^#\|^Defaults" "$W/agent.sudoers" | grep -q "[][*?]"'
check "kein ALL als Befehl für den Agenten" '! grep -Eq "NOPASSWD: *ALL|\) ALL" "$W/agent.sudoers"'
check "pocket-update ohne Argumente" 'grep -q "/usr/local/bin/pocket-update \"\"," "$W/agent.sudoers"'
check "pocket-status ohne Argumente" 'grep -q "/usr/local/bin/pocket-status \"\"," "$W/agent.sudoers"'
check "Neustart je Rolle mit festem argv" 'grep -q "pocket-restart role concierge," "$W/agent.sudoers" && grep -q "pocket-restart role bauen," "$W/agent.sudoers"'
check "ungültige Rollennamen ausgelassen" '! grep -q "x;y\|Böse" "$W/agent.sudoers"'
check "kein systemctl, bash, passkey-reset oder setup-code in der Allowlist" '! grep -v "^#" "$W/agent.sudoers" | grep -Eq "systemctl|bin/bash|passkey-reset|setup-code|reset-vault|pocket-hardening|pocket-priv"'
check "env_reset und secure_path" 'grep -q "^Defaults:agent env_reset" "$W/agent.sudoers" && grep -q "^Defaults:agent secure_path=" "$W/agent.sudoers"'
check "pocket-site als einziger Wrapper mit freien Argumenten" '[[ $(grep -c "pocket-site" "$W/agent.sudoers") == 1 ]]'
check "ungültige Agenten-Kennung → Fehler" '! hardening_sudoers_agent "a b" "x" >/dev/null'
printf 'agent ALL=(ALL) NOPASSWD: ALL\nunsinn ohne syntax ((\n' | hardening_install_sudoers "$W/sudoers.d/99-kaputt"
check "ungültige sudoers werden nicht übernommen" '[[ ! -e $W/sudoers.d/99-kaputt && ! -e $W/sudoers.d/99-kaputt.pocket-tmp ]]'
hardening_sudoers_admin admin-test | hardening_install_sudoers "$ADMIN_SUDOERS"
check "gültige sudoers mit Modus 0440" '[[ $(stat -c %a "$ADMIN_SUDOERS") == 440 ]]'

echo "## Vorbedingungen"
rm -f "$ADMIN_SUDOERS"
printf '# Created by cloud-init\n\n# User rules for agent\nagent ALL=(ALL) NOPASSWD:ALL\nanderer ALL=(ALL) NOPASSWD:ALL\n' > "$W/sudoers.d/90-cloud-init-users"
cp "$W/sudoers.d/90-cloud-init-users" "$W/orig-cloud-init"
POCKET_CONCIERGE_ADMIN_USER=""
hardening_settings
hardening_preflight "$REPO"
check "ohne Admin-Kennung: nicht aktiv" '[[ $HARDENING_ACTIVE == 0 && $FRONTDOOR_RUN_USER == agent ]]'
check "Meldung nennt die fehlende Admin-Kennung" 'grep -q "POCKET_CONCIERGE_ADMIN_USER fehlt" "$W/warn.log"'
hardening_apply
check "ohne Aktivierung: sudoers unverändert, keine Allowlist, keine Sicherung" 'cmp -s "$W/orig-cloud-init" "$W/sudoers.d/90-cloud-init-users" && [[ ! -e $AGENT_SUDOERS && ! -e $HARDENING_DIR/backup ]]'
check "ohne Aktivierung: kein Helfer gestartet" '[[ ! -e $W/systemctl.log ]]'

POCKET_CONCIERGE_ADMIN_USER=root hardening_settings
check "root als Admin-Kennung abgelehnt" 'hardening_admin_problems | grep -q "ungültig"'
POCKET_CONCIERGE_ADMIN_USER=agent hardening_settings
check "Agenten-Kennung als Admin abgelehnt" 'hardening_admin_problems | grep -q "ungültig"'
POCKET_CONCIERGE_ADMIN_USER=gibtesnicht-xyz hardening_settings
check "fehlende Kennung erkannt" 'hardening_admin_problems | grep -q "existiert nicht"'

# Admin-Kennung = diese Test-Kennung (existiert, hat Home und Shell); sudo -l per Attrappe
POCKET_CONCIERGE_ADMIN_USER="$ME"
sed -i "s/admin-test/$ME/" "$W/bin/fake-sudo"
hardening_settings
check "ohne sudoers-Datei und Bestätigung: zwei Probleme" '[[ $(hardening_admin_problems | wc -l) -ge 2 ]]'
hardening_sudoers_admin "$ME" | hardening_install_sudoers "$ADMIN_SUDOERS"
check "ohne Bestätigung: Login fehlt" 'hardening_admin_problems | grep -q "nicht bestätigt"'
mkdir -p "$HARDENING_DIR"
printf 'user=%s\n' "$ME" > "$HARDENING_DIR/admin-confirmed"
check "Admin-Kennung vollständig" '[[ -z $(hardening_admin_problems) ]]'
check "Klon, der nicht root gehört → Problem" 'hardening_tree_problems "$W" | grep -q "gehört nicht root"'
check "root-eigener Ordner ohne Schreibrecht → kein Problem" '[[ -z $(hardening_tree_problems /usr/lib/os-release 2>/dev/null; hardening_tree_problems /etc/default) ]]'
export HARDENING_SERVE_JSON="$W/serve.json"
echo '{"Web":{"h:443":{"Handlers":{"/":{"Proxy":"http://127.0.0.1:8080"}}}}}' > "$HARDENING_SERVE_JSON"
check "Tailnet über TCP 127.0.0.1 → Problem (fälschbar)" 'hardening_broker_problems | grep -q "fälschbar"'
echo '{"Web":{"h:443":{"Handlers":{"/":{"Proxy":"unix:/run/pocket-frontdoor/tailnet.sock"}}},"h:8443":{"Handlers":{"/":{"Proxy":"http://127.0.0.1:8081"}}}},"AllowFunnel":{"h:8443":true}}' > "$HARDENING_SERVE_JSON"
check "Tailnet über Unix-Socket ohne Schalter → Problem (Spec 065)" 'hardening_broker_problems | grep -q "Tailnet-Tür aus"'
export POCKET_CONCIERGE_TAILNET_SOCKET=1
check "Tailnet über Unix-Socket, Funnel über TCP → in Ordnung" '[[ -z $(hardening_broker_problems) ]]'
echo '{"Web":{"h:443":{"Handlers":{"/":{"Proxy":"unix:/run/pocket-frontdoor/tailscale.sock"}}}},"AllowFunnel":{"h:443":true}}' > "$HARDENING_SERVE_JSON"
check "gemeinsamer Eingang am Unix-Socket mit Funnel → in Ordnung" '[[ -z $(hardening_broker_problems) ]]'
echo '{"Web":{"h:443":{"Handlers":{"/":{"Proxy":"http://127.0.0.1:8080"}}}},"AllowFunnel":{"h:443":true}}' > "$HARDENING_SERVE_JSON"
check "gemeinsamer Eingang über TCP mit Funnel → Problem" 'hardening_broker_problems | grep -q "fälschbar"'
echo '{"Web":{"h:443":{"Handlers":{"/":{"Proxy":"unix:/run/pocket-frontdoor/tailscale.sock"}}},"h:8443":{"Handlers":{"/":{"Proxy":"http://127.0.0.1:8080"}}}},"AllowFunnel":{"h:8443":true}}' > "$HARDENING_SERVE_JSON"
check "Funnel auf den alten Tailnet-Port → Problem" 'hardening_broker_problems | grep -q "fälschbar"'
echo '{"Web":{"h:443":{"Handlers":{"/":{"Proxy":"unix:/run/pocket-frontdoor/tailscale.sock"}}},"h:10000":{"Handlers":{"/":{"Proxy":"http://127.0.0.1:8000"}}}}}' > "$HARDENING_SERVE_JSON"
check "zweiter Tailnet-Handler auf TCP → Problem" 'hardening_broker_problems | grep -q "fälschbar"'
: > "$HARDENING_SERVE_JSON"
check "serve nicht lesbar → Problem" 'hardening_broker_problems | grep -q "unbekannt"'
echo '{"Web":{"h:443":{"Handlers":{"/":{"Proxy":"unix:/run/pocket-frontdoor/tailnet.sock"}}}}}' > "$HARDENING_SERVE_JSON"
hardening_preflight "$W"
check "Klon nicht root-eigen: nicht aktiv" '[[ $HARDENING_ACTIVE == 0 ]]'
hardening_tree_problems() { :; }    # Klon als root-eigen annehmen
hardening_preflight "$W"
check "alle Vorbedingungen: aktiv, Frontdoor unter eigener Kennung" '[[ $HARDENING_ACTIVE == 1 && $FRONTDOOR_RUN_USER == pocket-frontdoor ]]'

echo "## Aktivieren und Rückweg"
POCKET_CONCIERGE_ROLES="concierge bauen"
hardening_apply
check "Allowlist installiert (0440, visudo)" '[[ $(stat -c %a "$AGENT_SUDOERS") == 440 ]] && "$VISUDO_BIN" -cq -f "$AGENT_SUDOERS"'
check "allgemeines sudo des Agenten auskommentiert" 'grep -q "^# pocket-h1 (Spec 016): agent ALL=(ALL) NOPASSWD:ALL" "$W/sudoers.d/90-cloud-init-users"'
check "andere Kennungen unverändert" 'grep -q "^anderer ALL=(ALL) NOPASSWD:ALL" "$W/sudoers.d/90-cloud-init-users"'
check "Datei weiter gültig" '"$VISUDO_BIN" -cq -f "$W/sudoers.d/90-cloud-init-users"'
check "Sicherung des Originals" 'cmp -s "$W/orig-cloud-init" "$HARDENING_DIR/backup/sudoers/90-cloud-init-users"'
check "Admin-Datei nicht angefasst" 'grep -q "^$ME ALL=(ALL:ALL) NOPASSWD: ALL" "$ADMIN_SUDOERS"'
check "Marker und Helfer" '[[ -e $HARDENING_DIR/active ]] && grep -q "enable --now pocket-privd.socket" "$W/systemctl.log"'
check "laut sudo -l kein ALL mehr" '! hardening_has_all agent'
hardening_apply
check "zweiter Lauf: Sicherung bleibt das Original" 'cmp -s "$W/orig-cloud-init" "$HARDENING_DIR/backup/sudoers/90-cloud-init-users"'
check "Statuszeile: aktiv" 'hardening_status_line | grep -q "H1 aktiv"'
# Bereits aktiv, Vorbedingung fällt weg: nicht still zurücknehmen
rm -f "$HARDENING_DIR/admin-confirmed"
hardening_preflight "$W"
check "aktiv und Admin-Bestätigung weg: bleibt aktiv, warnt" '[[ $HARDENING_ACTIVE == 1 ]] && grep -q "bleibt aktiv" "$W/warn.log"'
hardening_revert
check "Rückweg: Original zurück" 'cmp -s "$W/orig-cloud-init" "$W/sudoers.d/90-cloud-init-users"'
check "Rückweg: Allowlist und Marker weg, Helfer aus" '[[ ! -e $AGENT_SUDOERS && ! -e $HARDENING_DIR/active ]] && grep -q "disable --now pocket-privd.socket" "$W/systemctl.log"'
check "Rückweg: Admin-Kennung bleibt" '[[ -e $ADMIN_SUDOERS ]]'
check "Rückweg: Sicherung beiseitegelegt" 'ls -d "$HARDENING_DIR"/backup.* >/dev/null 2>&1 && [[ ! -d $HARDENING_DIR/backup ]]'

echo "## Schalter 0: nichts ändert sich"
POCKET_CONCIERGE_HARDENING=0 POCKET_CONCIERGE_ADMIN_USER=""
hardening_settings
hardening_preflight "$REPO"
check "Schalter 0: nicht aktiv, keine Meldung" '[[ $HARDENING_ACTIVE == 0 && ${#HARDENING_PROBLEMS[@]} == 0 && $FRONTDOOR_RUN_USER == agent ]]'
# shellcheck source=/dev/null  # host/lib/broker.sh
source "$REPO/host/lib/broker.sh"
check "broker.env ohne PKB_HARDENING" '! broker_env | grep -q PKB_HARDENING'
HARDENING_ACTIVE=1
check "broker.env mit H1: PKB_HARDENING=1" 'broker_env | grep -qx PKB_HARDENING=1'
HARDENING_ACTIVE=0
sed -e "s/@USER@/agent/g" -e "s/@FRONTDOOR_USER@/agent/g" "$REPO/host/systemd/pocket-frontdoor.service" > "$W/fd.service"
check "Frontdoor-Unit mit Schalter 0: User=agent wie bisher" 'grep -qx "User=agent" "$W/fd.service"'
check "Helfer-Socket nur für die Broker-Kennung" 'grep -qx "SocketMode=0600" "$REPO/host/systemd/pocket-privd.socket" && grep -qx "SocketUser=pocket-broker" "$REPO/host/systemd/pocket-privd.socket"'
check "Helfer ohne Shell, mit python3 -I" 'grep -q "^ExecStart=/usr/bin/python3 -I @REPO_DIR@/host/lib/pocket_privd.py serve pocket-broker$" "$REPO/host/systemd/pocket-privd@.service"'

echo "## Positivliste für pocket-update"
check "Doku und Specs frei" 'printf "docs/a.md\nspecs/016/x.md\nREADME.md\n" | hardening_update_outside'
check "host/ braucht Freigabe" '[[ $(printf "docs/a.md\nhost/setup-host.sh\n" | hardening_update_outside) == host/setup-host.sh ]]'
for p in server/web/app.js broker/pocket_broker/static/app.js server/main.py server/requirements.txt CLAUDE.md docs .github/workflows/host.yml x/docs/a.md; do
  check "braucht Freigabe: $p" '! hardening_update_free_path "$p"'
done

echo "## pocket-restart"
cat > "$W/env" <<EOF
POCKET_CONCIERGE_USER=agent
POCKET_CONCIERGE_ROLES="concierge bauen"
EOF
restart() { POCKET_CONCIERGE_ENV_FILE="$W/env" POCKET_RESTART_ALLOW_USER=1 POCKET_SYSTEMCTL="$W/bin/systemctl" \
  bash "$REPO/host/bin/pocket-restart" "$@" >/dev/null 2>&1; }
: > "$W/systemctl.log"
check "Rolle neu starten" 'restart role bauen && grep -qx "restart -- pocket-role@bauen.service" "$W/systemctl.log"'
check "Server und Watcher" 'restart server && restart watch && grep -qx "restart -- pocket-watch.service" "$W/systemctl.log"'
check "Frontdoor nur reload" 'restart frontdoor && grep -qx "reload -- pocket-frontdoor.service" "$W/systemctl.log"'
: > "$W/systemctl.log"
for args in "role unbekannt" "role" "role bauen extra" "role x@y" "role ../x" "ssh" "server x" ""; do
  # shellcheck disable=SC2086
  check "abgewiesen: '$args'" '! restart $args'
done
check "abgewiesen: Leerzeichen im Namen" '! restart role "bauen ssh.service"'
check "abgewiesen: Unit-Name direkt" '! restart role "bauen.service"'
check "bei Abweisung kein systemctl" '[[ ! -s $W/systemctl.log ]]'

echo "## pocket-update"
git init -q --bare --initial-branch=main "$W/origin.git"
git clone -q "$W/origin.git" "$W/dev" 2>/dev/null
git -C "$W/dev" config user.email t@example.invalid
git -C "$W/dev" config user.name Test
mkdir -p "$W/dev/docs" "$W/dev/host"
echo a > "$W/dev/docs/a.md"
echo s > "$W/dev/host/setup-host.sh"
git -C "$W/dev" add -A && git -C "$W/dev" commit -qm start && git -C "$W/dev" push -q origin HEAD:main 2>/dev/null
git clone -q "$W/origin.git" "$W/checkout" 2>/dev/null
cat > "$W/setup" <<EOF
#!/usr/bin/env bash
echo SETUP >> "$W/setup.log"
EOF
cat > "$W/bin/pocket-priv" <<EOF
#!/usr/bin/env bash
echo "\$*" >> "$W/priv.log"
exit \${FAKE_PRIV_RC:-75}
EOF
chmod 755 "$W/setup" "$W/bin/pocket-priv"
cat > "$W/env" <<EOF
POCKET_CONCIERGE_USER=$ME
POCKET_CONCIERGE_ROLES="concierge"
POCKET_CONCIERGE_HARDENING=1
POCKET_CONCIERGE_ADMIN_USER=admin-test
EOF
update() { POCKET_CONCIERGE_ENV_FILE="$W/env" POCKET_UPDATE_ALLOW_USER=1 POCKET_UPDATE_CHECKOUT="$W/checkout" \
  POCKET_UPDATE_SETUP="$W/setup" POCKET_PRIV_CMD="$W/bin/pocket-priv" POCKET_HARDENING_DIR="$W/etc/hardening" \
  POCKET_CONCIERGE_UPDATE_WAIT=1s bash "$REPO/host/bin/pocket-update" "$@" > "$W/update.out" 2>&1; }
head_of() { git -C "$1" rev-parse HEAD; }
commit_dev() { echo "$2" >> "$W/dev/$1"; git -C "$W/dev" commit -qam "$1"; git -C "$W/dev" push -q origin HEAD:main 2>/dev/null; head_of "$W/dev"; }
mkdir -p "$W/etc/hardening"
touch "$W/etc/hardening/active"
start="$(head_of "$W/checkout")"

new="$(commit_dev docs/a.md zwei)"
: > "$W/setup.log"
check "H1, nur Doku geändert: ohne Freigabe eingespielt" 'SUDO_UID=$(id -u) SUDO_USER=$ME update && [[ $(head_of "$W/checkout") == "$new" ]] && grep -q SETUP "$W/setup.log" && [[ ! -e $W/priv.log ]]'

cur="$new"
new="$(commit_dev host/setup-host.sh boese)"
: > "$W/setup.log"
update_rc=0
SUDO_UID=$(id -u) SUDO_USER=$ME update || update_rc=$?
check "H1, host/ geändert, Aufruf durch Agent: Anfrage mit Commit-Hash" 'grep -q "^request pocket-update $new --zweck" "$W/priv.log"'
check "ohne Freigabe: Exit 75, nichts eingespielt" '[[ $update_rc == 75 && $(head_of "$W/checkout") == "$cur" && ! -s $W/setup.log ]]'
check "Meldung: Update NICHT eingespielt" 'grep -q "NICHT eingespielt" "$W/update.out"'
update_rc=0
FAKE_PRIV_RC=69 SUDO_UID=$(id -u) SUDO_USER=$ME update || update_rc=$?
check "Broker nicht erreichbar: verständliche Meldung, Exit 69" '[[ $update_rc == 69 ]] && grep -q "Broker nicht erreichbar: Freigabe nötig" "$W/update.out"'
check "Aufruf durch Admin-Kennung: ohne Freigabe eingespielt" 'SUDO_UID=99999 SUDO_USER=admin-test update && [[ $(head_of "$W/checkout") == "$new" ]] && grep -q SETUP "$W/setup.log"'

git -C "$W/checkout" checkout -q --detach "$cur"
: > "$W/setup.log"
check "--apply über sudo abgewiesen" '! SUDO_USER=$ME update --apply "$new" && [[ $(head_of "$W/checkout") == "$cur" ]]'
check "--apply mit ungültigem Commit abgewiesen" '! update --apply "abc;id" && ! update --apply "$(printf f%.0s {1..40})"'
newer="$(commit_dev docs/a.md drei)"
check "--apply spielt genau den freigegebenen Commit ein (nicht den neuesten)" 'update --apply "$new" && [[ $(head_of "$W/checkout") == "$new" && $new != "$newer" ]] && grep -q SETUP "$W/setup.log"'
check "pocket-update nimmt sonst keine Argumente" '! update --irgendwas'

sed -i 's/^POCKET_CONCIERGE_HARDENING=1/POCKET_CONCIERGE_HARDENING=0/' "$W/env"
: > "$W/priv.log"
evil="$(commit_dev host/setup-host.sh noch-was)"
check "Schalter 0: wie bisher (reset --hard origin/main, keine Anfrage)" 'SUDO_UID=$(id -u) SUDO_USER=$ME update && [[ $(head_of "$W/checkout") == "$evil" && ! -s $W/priv.log ]]'

echo "## pocket-hardening"
cat > "$W/env" <<EOF
POCKET_CONCIERGE_USER=agent
POCKET_CONCIERGE_ROLES="concierge"
POCKET_CONCIERGE_ADMIN_USER=admin-test
EOF
hard() { POCKET_CONCIERGE_ENV_FILE="$W/env" POCKET_HARDENING_ALLOW_USER=1 POCKET_REPO_DIR="$W" \
  bash "$REPO/host/bin/pocket-hardening" "$@" > "$W/hard.out" 2>&1; }
check "confirm-admin ohne Login als Admin abgewiesen" '! SUDO_USER=agent hard confirm-admin && grep -q "bitte als admin-test" "$W/hard.out"'
check "check meldet fehlende Vorbedingungen" '! hard check && grep -q "^FEHLT" "$W/hard.out"'
check "on ohne Vorbedingungen ändert nichts" '! hard on && ! grep -q HARDENING=1 "$W/env"'
check "prepare lehnt die Agenten-Kennung ab" '! hard prepare --admin agent'
check "prepare lehnt ungültige Namen ab" '! hard prepare --admin "a b"'

echo
if ((fails)); then echo "$fails Test(s) fehlgeschlagen"; exit 1; fi
echo "Alle Tests bestanden"
