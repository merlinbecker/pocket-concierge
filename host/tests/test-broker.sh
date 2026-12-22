#!/usr/bin/env bash
# Host-Tests für den Rechte-Broker (Spec 005), ohne root und ohne Netz:
#   - Prüfung von OpenBao (GPG-Signatur, Fingerabdruck, checksums.txt, SHA-256) mit eigenem Testschlüssel
#   - Installation mit Attrappe für curl (lokale Dateien), Idempotenz
#   - Konfiguration von OpenBao, broker.env (Allowlist aus server.env), Units (Härtung)
#   - pocket-broker spool: Credential-Dateien für Dienste und Broker, Hinweise an den Concierge, Müll verwerfen
# Optional: PKB_TEST_OPENBAO_DIR mit echtem Release (checksums.txt, .gpgsig, tar.gz) prüft die echte Signatur.
#
#   bash host/tests/test-broker.sh

# shellcheck disable=SC2016,SC2034  # Prüfungen als Text für eval; Variablen liest host/lib/broker.sh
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
CONF_DIR="$W/etc"
REPO_DIR="$REPO"
POCKET_CONCIERGE_ROLES="concierge bauen"
mkdir -p "$CONF_DIR"
# shellcheck source=/dev/null  # host/lib/broker.sh
source "$REPO/host/lib/broker.sh"
broker_settings

# ---------- Testschlüssel und gefälschtes Release ----------
export GNUPGHOME="$W/gnupg"
mkdir -m 700 "$GNUPGHOME"
gpg --batch --quiet --passphrase '' --quick-gen-key "Test <test@example.invalid>" rsa2048 sign never 2>/dev/null
gpg --batch --armor --export > "$W/test-key.asc"
TEST_FPR="$(gpg --batch --with-colons --list-keys 2>/dev/null | awk -F: '$1=="fpr"{print $10; exit}')"
REL="$W/release/v9.9.9"
mkdir -p "$REL" "$W/src"
printf '#!/bin/sh\necho "OpenBao v9.9.9 (Test)"\n' > "$W/src/bao"
chmod 755 "$W/src/bao"
ARCH="$(openbao_arch)"
FILE="openbao_9.9.9_linux_${ARCH}.tar.gz"
tar -czf "$REL/$FILE" -C "$W/src" bao
SHA="$(sha256sum "$REL/$FILE" | cut -d' ' -f1)"
printf '%s  %s\n%s  other.tar.gz\n' "$SHA" "$FILE" "$(printf 0%.0s {1..64})" > "$REL/checksums.txt"
gpg --batch --quiet --detach-sign -o "$REL/checksums.txt.gpgsig" "$REL/checksums.txt"
unset GNUPGHOME

OPENBAO_GPG_KEY_FILE="$W/test-key.asc"
OPENBAO_GPG_FPR="$TEST_FPR"

check "Prüfung: Signatur, Liste und SHA-256 stimmen" 'openbao_verify "$REL" "$FILE" "$SHA"'
check "Prüfung: falsche festgelegte SHA-256 → Fehler" '! openbao_verify "$REL" "$FILE" "$(printf 1%.0s {1..64})"'
check "Prüfung: ungültige SHA-256 → Fehler" '! openbao_verify "$REL" "$FILE" "abc"'
cp -r "$REL" "$W/bad1"
echo "x" >> "$W/bad1/$FILE"
check "Prüfung: veränderte Datei → Fehler" '! openbao_verify "$W/bad1" "$FILE" "$SHA"'
cp -r "$REL" "$W/bad2"
sed -i "s/^$SHA/$(printf 2%.0s {1..64})/" "$W/bad2/checksums.txt"
check "Prüfung: veränderte checksums.txt (Signatur) → Fehler" '! openbao_verify "$W/bad2" "$FILE" "$SHA"'
OPENBAO_GPG_FPR=0000000000000000000000000000000000000000
check "Prüfung: falscher Fingerabdruck → Fehler" '! openbao_verify "$REL" "$FILE" "$SHA"'
OPENBAO_GPG_FPR="$TEST_FPR"

# ---------- Installation mit Attrappe für curl ----------
mkdir -p "$W/bin"
cat > "$W/bin/curl" <<EOF
#!/usr/bin/env bash
# Attrappe: holt https://…/download/v<ver>/<datei> aus $W/release
out="" url=""
while ((\$#)); do case \$1 in -o) out="\$2"; shift 2 ;; -*) shift ;; *) url="\$1"; shift ;; esac; done
echo "\$url" >> "$W/curl.log"
src="$W/release/\${url#*/download/}"
[[ -f \$src ]] && cp "\$src" "\$out"
EOF
chmod 755 "$W/bin/curl"
PATH="$W/bin:$PATH"
OPENBAO_VERSION=9.9.9
OPENBAO_PREFIX="$W/opt"
OPENBAO_BIN_LINK="$W/bao-link"
OPENBAO_URL="https://example.invalid/download"
check "Installation: abweichende Version ohne SHA-256 abgelehnt" '! openbao_install'
OPENBAO_SHA256="$SHA"
check "Installation: geprüft und installiert" 'openbao_install'
check "Installation: Link zeigt auf Binärdatei" '[[ $("$OPENBAO_BIN_LINK") == *9.9.9* ]]'
calls=$(wc -l < "$W/curl.log")
check "Installation: zweiter Lauf lädt nichts" 'openbao_install && [[ $(wc -l < "$W/curl.log") == "$calls" ]]'
rm -rf "$OPENBAO_PREFIX"
OPENBAO_SHA256="$(printf 3%.0s {1..64})"
check "Installation: falsche SHA-256 installiert nichts" '! openbao_install && [[ ! -e $OPENBAO_PREFIX/9.9.9/bao ]]'
OPENBAO_VERSION="$OPENBAO_DEFAULT_VERSION" OPENBAO_SHA256=""
check "Standard: SHA-256 für amd64 und arm64 festgelegt" '[[ ${OPENBAO_DEFAULT_SHA256[amd64]} =~ ^[0-9a-f]{64}$ && ${OPENBAO_DEFAULT_SHA256[arm64]} =~ ^[0-9a-f]{64}$ ]]'
check "Standard: Schlüssel im Repo hat den festgelegten Fingerabdruck" \
  '[[ $(gpg --batch --homedir "$W" --with-colons --show-keys "$REPO/host/lib/openbao-gpg-pub-20240618.asc" 2>/dev/null | awk -F: '"'"'$1=="fpr"{print $10; exit}'"'"') == 66D15FDD87287219C8E15478D200CD702853E6D0 ]]'

# Optional: echtes Release (CI lädt es ohnehin für den Integrationstest)
if [[ -n ${PKB_TEST_OPENBAO_DIR:-} ]]; then
  OPENBAO_GPG_KEY_FILE="$REPO/host/lib/openbao-gpg-pub-20240618.asc"
  OPENBAO_GPG_FPR=66D15FDD87287219C8E15478D200CD702853E6D0
  real="openbao_${OPENBAO_DEFAULT_VERSION}_linux_amd64.tar.gz"
  check "Echtes Release: Signatur und festgelegte SHA-256" \
    'openbao_verify "$PKB_TEST_OPENBAO_DIR" "$real" "${OPENBAO_DEFAULT_SHA256[amd64]}"'
fi

# ---------- Konfiguration ----------
hcl="$(openbao_config /var/lib/openbao/data /run/openbao/openbao.sock openbao pocket-broker)"
check "OpenBao: keine UI" '[[ $hcl == *"ui = false"* ]]'
check "OpenBao: kein Cluster" '[[ $hcl == *"disable_clustering = true"* ]]'
check "OpenBao: pebbledb" '[[ $hcl == *"storage \"pebbledb\""* ]]'
check "OpenBao: nur Unix-Socket, Gruppe pocket-broker, 0660" \
  '[[ $hcl == *"listener \"unix\""* && $hcl == *"socket_group = \"pocket-broker\""* && $hcl == *"0660"* && $hcl != *tcp* ]]'

printf 'PDC_TOKEN=x\nPDC_ALLOWED_LOGINS=a@example.org,b@example.org\n' > "$CONF_DIR/server.env"
envtext="$(broker_env)"
check "broker.env: Logins aus server.env" '[[ $envtext == *"PKB_ALLOWED_LOGINS=a@example.org,b@example.org"* ]]'
check "broker.env: Rollen und Ziele" '[[ $envtext == *"PKB_ROLES=concierge bauen"* && $envtext == *"PKB_DELIVER_TARGETS=pocket-server"* ]]'
check "broker.env: kein PDC_TOKEN" '[[ $envtext != *PDC_TOKEN* ]]'
check "broker.env: GitHub (Spec 022) ohne Zeile im Standard" '[[ $envtext != *PKB_GITHUB* && $envtext != *PKB_GIT_PORT* ]]'
envoff="$(POCKET_CONCIERGE_BROKER_GITHUB=0 POCKET_CONCIERGE_BROKER_GIT_PORT=7999 broker_env)"
check "broker.env: GitHub abschaltbar, Port einstellbar" '[[ $envoff == *"PKB_GITHUB=0"* && $envoff == *"PKB_GIT_PORT=7999"* ]]'

# ---------- Units ----------
u="$REPO/host/systemd"
for d in "User=openbao" "MemorySwapMax=0" "LimitCORE=0" "ProtectSystem=strict" "PrivateNetwork=true" \
         "RestrictAddressFamilies=AF_UNIX" "NoNewPrivileges=true" "CapabilityBoundingSet=" "ProtectHome=true"; do
  check "openbao.service: $d" 'grep -qx "$d" "$u/openbao.service"'
done
for d in "User=pocket-broker" "MemorySwapMax=0" "LimitCORE=0" "ProtectSystem=strict" "NoNewPrivileges=true" \
         "ImportCredential=pocket-broker.openbao-approle" "StateDirectoryMode=0700" "UMask=0077"; do
  check "pocket-broker.service: $d" 'grep -qx "$d" "$u/pocket-broker.service"'
done
check "pocket-broker.service: keine OAuth-Kopie, kein web-origin (Spec 034)" \
  '! grep -q "github-oauth\|web-origin" "$u/pocket-broker.service"'
check "openbao.service: kein TCP" '! grep -q "AF_INET" "$u/openbao.service"'
check "pocket-broker.service: AF_NETLINK für sock_diag (Spec 022)" 'grep -qx "RestrictAddressFamilies=AF_UNIX AF_INET AF_INET6 AF_NETLINK" "$u/pocket-broker.service"'
check "Spool: path-Unit beobachtet outbox und notify" \
  'grep -q "DirectoryNotEmpty=/var/lib/pocket-broker/outbox" "$u/pocket-broker-spool.path" && grep -q "DirectoryNotEmpty=/var/lib/pocket-broker/notify" "$u/pocket-broker-spool.path"'
if command -v systemd-analyze >/dev/null 2>&1; then
  mkdir -p "$W/units"
  for f in openbao.service pocket-broker.service pocket-broker-spool.service pocket-broker-spool.path; do
    sed -e "s|@REPO_DIR@|$REPO|g" -e "s|@USER_HOME@|/home/agent|g" "$u/$f" > "$W/units/$f"
  done
  out="$(SYSTEMD_LOG_LEVEL=err systemd-analyze verify --man=no "$W/units/"*.service "$W/units/"*.path 2>&1 | grep -v 'is not executable' || true)"
  if [[ -z $out ]]; then ok "systemd-analyze verify (ohne fehlende Programme)"; else fail "systemd-analyze verify: $out"; fi
fi

# ---------- pocket-broker spool ----------
ME="$(id -un)"
D="$W/spool"
mkdir -p "$D/data/outbox" "$D/data/notify" "$D/credstore" "$D/credplain" "$D/cred" "$D/home/roles/concierge/inbox"
printf 'PKB_DELIVER_TARGETS=pocket-server\nPKB_CONCIERGE_ROLE=concierge\n' > "$D/broker.env"
cat > "$W/bin/systemctl" <<EOF
#!/usr/bin/env bash
[[ \$1 == show ]] && { echo "$ME"; exit 0; }
exit 0
EOF
cat > "$W/bin/systemd-creds" <<'EOF'
#!/usr/bin/env bash
# Attrappe: "verschlüsselt" durch Voranstellen einer Kennung
[[ $1 == encrypt ]] || exit 1
{ echo "ENC:${2#--name=}"; cat "$3"; } > "$4"
EOF
cat > "$W/bin/runuser" <<'EOF'
#!/usr/bin/env bash
# Attrappe: runuser -u <nutzer> -- befehl … → befehl …
shift 3
exec "$@"
EOF
cat > "$W/inbox" <<EOF
#!/usr/bin/env bash
echo "\$*" >> "$D/inbox.args"
cat >> "$D/inbox.body"
EOF
chmod 755 "$W/bin/"* "$W/inbox"
printf '{"role_id":"r","secret_id":"s"}' > "$D/data/outbox/pocket-broker--openbao-approle"
mkdir -p "$D/credstore" && printf 'ENC:alt' > "$D/credstore/pocket-broker.github-oauth"   # Rest des Step-ups
printf 'PDC_GITHUB_CLIENT_ID=id\nPDC_GITHUB_CLIENT_SECRET=geheim-test\n' > "$D/data/outbox/pocket-server--github-oauth"
printf 'PDC_GITHUB_CLIENT_ID=id\nPDC_GITHUB_CLIENT_SECRET=geheim-test\n' > "$D/data/outbox/pocket-broker--github-oauth"
printf 'x' > "$D/data/outbox/pocket-broker--sonstwas"
printf 'x' > "$D/data/outbox/ssh--keys"
printf 'x' > "$D/data/outbox/../outbox/Böse Datei"
printf 'Rechte-Broker: Tresor versiegelt (Test)\n' > "$D/data/notify/1.txt"
printf 'kaputt' > "$D/data/notify/2.bin"
run_spool() {
  env PATH="$PATH" POCKET_CONCIERGE_ENV_FILE=/nonexistent POCKET_CONCIERGE_USER="$ME" POCKET_BROKER_ALLOW_USER=1 \
    POCKET_BROKER_DATA="$D/data" POCKET_BROKER_ENV="$D/broker.env" POCKET_BROKER_CREDSTORE="$D/credstore" \
    POCKET_BROKER_CREDSTORE_PLAIN="$D/credplain" POCKET_BROKER_CRED_ROOT="$D/cred" POCKET_BROKER_INBOX_CMD="$W/inbox" \
    bash "$REPO/host/bin/pocket-broker" spool
}
run_spool >"$W/spool.out" 2>&1
check "Spool: Broker-Zugang verschlüsselt abgelegt" '[[ $(head -1 "$D/credstore/pocket-broker.openbao-approle") == ENC:pocket-broker.openbao-approle ]]'
check "Spool: keine OAuth-Kopie mehr für den Broker, Rest entfernt (Spec 034)" \
  '[[ ! -e $D/credstore/pocket-broker.github-oauth && ! -e $D/credplain/pocket-broker.github-oauth ]] && grep -q "Spec 034" "$W/spool.out"'
check "Spool: unbekanntes Broker-Credential verworfen" '[[ ! -e $D/credstore/pocket-broker.sonstwas && ! -e $D/cred/pocket-broker ]]'
check "Spool: Credential für pocket-server mit 0600" \
  '[[ $(stat -c %a "$D/cred/pocket-server/github-oauth") == 600 && $(stat -c %a "$D/cred/pocket-server") == 700 ]] && grep -q "CLIENT_SECRET=geheim-test" "$D/cred/pocket-server/github-oauth"'
check "Spool: fremder Dienst verworfen" '[[ ! -e $D/cred/ssh ]] && grep -q "kein Auslieferungsziel" "$W/spool.out"'
check "Spool: outbox leer" '[[ -z $(ls -A "$D/data/outbox") ]]'
check "Spool: Hinweis an den Concierge" 'grep -q -- "--to concierge --from broker" "$D/inbox.args" && grep -q "versiegelt" "$D/inbox.body"'
check "Spool: notify leer, Fremdes verworfen" '[[ -z $(ls -A "$D/data/notify") ]] && ! grep -q kaputt "$D/inbox.body"'
check "Spool: Geheimnis nicht in der Ausgabe" '! grep -q geheim-test "$W/spool.out"'
: > "$D/data/outbox/pocket-server--github-oauth.delete"
run_spool >/dev/null 2>&1
check "Spool: Entfernen-Marke löscht Credential" '[[ ! -e $D/cred/pocket-server/github-oauth ]]'
printf '{}' > "$D/data/outbox/pocket-broker--openbao-approle"
printf '#!/usr/bin/env bash\nexit 1\n' > "$W/bin/systemd-creds"
run_spool >"$W/spool.out" 2>&1
check "Spool: ohne systemd-creds nur root-lesbar als Rückfall" \
  '[[ $(stat -c %a "$D/credplain/pocket-broker.openbao-approle") == 600 ]] && grep -q "systemd-creds nicht nutzbar" "$W/spool.out"'

# ---------- Spool: Neustart einer Rolle nach MCP-Freigabe (Spec 059) ----------
printf 'PKB_DELIVER_TARGETS=pocket-server\nPKB_CONCIERGE_ROLE=concierge\nPKB_ROLES=concierge bauen\n' > "$D/broker.env"
printf '#!/usr/bin/env bash\necho "$*" >> "%s/systemd-run.log"\n' "$D" > "$W/bin/systemd-run"
chmod 755 "$W/bin/systemd-run"
: > "$D/data/outbox/rolle-neustart--bauen"
: > "$D/data/outbox/rolle-neustart--fremd"
run_spool >"$W/spool.out" 2>&1
check "Spool: Neustart der Rolle als eigene Unit, sobald frei" \
  'grep -q -- "--unit=pocket-role-neustart-bauen /usr/local/bin/pocket-maintenance restart-idle bauen" "$D/systemd-run.log"'
check "Spool: Neustart unbekannter Rolle verworfen" '! grep -q fremd "$D/systemd-run.log" && grep -q "unbekannte Rolle" "$W/spool.out"'
check "Spool: Marken entfernt" '[[ -z $(ls -A "$D/data/outbox") ]]'
# ---------- Spool: Claude-Anmeldung (Spec 061) ----------
cat > "$W/bin/systemctl" <<EOF
#!/usr/bin/env bash
[[ \$1 == show ]] && { echo "$ME"; exit 0; }
echo "\$*" >> "$D/systemctl.log"
exit 0
EOF
chmod 755 "$W/bin/systemctl"
CT="sk-ant-oat01-SpoolTestToken_0123456789-abcdefABCDEF"
: > "$D/systemd-run.log"
printf '%s' "$CT" > "$D/data/outbox/claude-anmeldung"
run_spool >"$W/spool.out" 2>&1
check "Spool: Claude-Anmeldung als Datei 0600 mit genau einer Variable" \
  '[[ $(stat -c %a "$D/cred/claude-anmeldung.env") == 600 ]] && [[ $(grep -v "^#" "$D/cred/claude-anmeldung.env") == "CLAUDE_CODE_OAUTH_TOKEN=$CT" ]]'
check "Spool: Claude-Anmeldung → Rollen im Leerlauf neu, nur wo nötig" \
  'grep -q -- "--unit=pocket-role-neustart-claude /usr/local/bin/pocket-maintenance restart-idle --anmeldung concierge bauen" "$D/systemd-run.log"'
check "Spool: Eingangs-Queue liest die Anmeldung neu" 'grep -q "try-restart pocket-eingang.service" "$D/systemctl.log"'
check "Spool: Token nicht in der Ausgabe, Marke weg" '! grep -q "$CT" "$W/spool.out" && [[ -z $(ls -A "$D/data/outbox") ]]'
printf 'abc\nANTHROPIC_API_KEY=sk-ant-api03-boese-boese-boese' > "$D/data/outbox/claude-anmeldung"
: > "$D/systemd-run.log"
run_spool >"$W/spool.out" 2>&1
check "Spool: Claude-Anmeldung mit fremden Zeichen verworfen, alte Datei bleibt" \
  'grep -q "unerwartete Zeichen" "$W/spool.out" && grep -q "=$CT" "$D/cred/claude-anmeldung.env" && ! grep -q ANTHROPIC "$D/cred/claude-anmeldung.env" && [[ ! -s $D/systemd-run.log ]]'
: > "$D/data/outbox/claude-anmeldung.delete"
run_spool >"$W/spool.out" 2>&1
check "Spool: Löschen entfernt die Datei und startet Rollen mit Token neu" \
  '[[ ! -e $D/cred/claude-anmeldung.env ]] && grep -q -- "restart-idle --anmeldung" "$D/systemd-run.log"'
# ---------- Spool: volle Claude-Anmeldung (Spec 062) ----------
CH="$D/rollenhome"
mkdir -p "$CH/.claude"
ms_now=$(( $(date +%s) * 1000 ))
full_json() {  # $1 = Refresh-Token (erfunden), $2 = Ende in ms, $3 = Zusatz auf oberster Ebene
  printf '{"claudeAiOauth":{"accessToken":"sk-ant-oat01-FAKEaccess0123456789","refreshToken":"%s","expiresAt":%s,"refreshTokenExpiresAt":%s,"scopes":["user:inference"],"subscriptionType":"max"}%s}' \
    "$1" "$ms_now" "$2" "${3:-}"
}
FR="sk-ant-ort01-SpoolFullFAKE0123456789"
printf '{"claudeAiOauth":{"refreshToken":"sk-ant-ort01-ALTalt0123456789"}}' > "$CH/.claude/.credentials.json"
: > "$D/systemd-run.log"
full_json "$FR" $(( ms_now + 30 * 86400000 )) > "$D/data/outbox/claude-anmeldung-voll"
run_full() { POCKET_BROKER_CLAUDE_HOME="$CH" run_spool; }
run_full >"$W/spool.out" 2>&1
check "Spool voll: .credentials.json ersetzt (0600), Sicherung der vorigen" \
  '[[ $(stat -c %a "$CH/.claude/.credentials.json") == 600 ]] && [[ $(jq -r .claudeAiOauth.refreshToken "$CH/.claude/.credentials.json") == "$FR" ]] &&
   grep -q ALTalt "$CH/.claude/.credentials.json.vorher"'
check "Spool voll: alle Rollen im Leerlauf neu (--voll)" \
  'grep -q -- "--unit=pocket-role-neustart-claude-voll /usr/local/bin/pocket-maintenance restart-idle --voll concierge bauen" "$D/systemd-run.log"'
check "Spool voll: Meldung ohne Wert, Marke weg" \
  'grep -q "eingespielt" "$W/spool.out" && ! grep -q "$FR" "$W/spool.out" && [[ -z $(ls -A "$D/data/outbox") ]]'
before="$(sha256sum < "$CH/.claude/.credentials.json")"
for bad in extra json abgelaufen gross; do
  case $bad in
    extra) full_json "sk-ant-ort01-BOESEboese0123456789" $(( ms_now + 86400000 )) ',"ANTHROPIC_API_KEY":"x"' ;;
    json) printf '{kaputt' ;;
    abgelaufen) full_json "sk-ant-ort01-BOESEboese0123456789" $(( ms_now - 1000 )) ;;
    gross) head -c 20000 /dev/zero | tr '\0' ' ' ;;
  esac > "$D/data/outbox/claude-anmeldung-voll"
  : > "$D/systemd-run.log"
  run_full >"$W/spool.out" 2>&1
  check "Spool voll: verworfen ($bad), Datei unverändert, kein Neustart" \
    '[[ $(sha256sum < "$CH/.claude/.credentials.json") == "$before" ]] && [[ ! -s $D/systemd-run.log ]] && grep -q "verworfen" "$W/spool.out" && [[ -z $(ls -A "$D/data/outbox") ]]'
done
mv "$CH/.claude/.credentials.json" "$D/echte.json"
ln -s "$D/echte.json" "$CH/.claude/.credentials.json"
full_json "sk-ant-ort01-NEUneu0123456789" $(( ms_now + 86400000 )) > "$D/data/outbox/claude-anmeldung-voll"
: > "$D/systemd-run.log"
run_full >"$W/spool.out" 2>&1
check "Spool voll: Symlink am Ziel → nichts geändert, kein Neustart" \
  '[[ -L $CH/.claude/.credentials.json ]] && [[ $(sha256sum < "$D/echte.json") == "$before" ]] && grep -q Symlink "$W/spool.out" && [[ ! -s $D/systemd-run.log ]]'
ln -s "$D/echte.json" "$D/data/outbox/claude-anmeldung-voll"
run_full >"$W/spool.out" 2>&1
check "Spool voll: Symlink als Marke verworfen, Ziel des Links unberührt (kein shred)" \
  '[[ -z $(ls -A "$D/data/outbox") ]] && [[ ! -s $D/systemd-run.log ]] && [[ $(sha256sum < "$D/echte.json") == "$before" ]]'
rm -f "$CH/.claude/.credentials.json"

check "Units: Rollen und Eingangs-Queue lesen die Kopie optional" \
  'grep -qx "EnvironmentFile=-/etc/pocket-concierge/credentials/claude-anmeldung.env" "$REPO/host/systemd/pocket-role@.service" &&
   grep -qx "EnvironmentFile=-/etc/pocket-concierge/credentials/claude-anmeldung.env" "$REPO/host/systemd/pocket-eingang.service"'
check "Units und Skripte: nirgends ANTHROPIC_API_KEY gesetzt" '! grep -rqE "^(Environment=)?ANTHROPIC_API_KEY=|export ANTHROPIC_API_KEY" "$REPO/host/systemd" "$REPO/host/bin"'
check "pocket-broker.service: /home leer, nur Versionen von Claude Code lesend (Spec 061)" \
  'grep -qx "ProtectHome=tmpfs" "$u/pocket-broker.service" && grep -qx "BindReadOnlyPaths=-@USER_HOME@/.local/share/claude/versions" "$u/pocket-broker.service"'
envclaude="$(USER_HOME=/home/agent broker_env)"
check "broker.env: PKB_CLAUDE_BIN aus dem Home der Rollen-Kennung" \
  '[[ $envclaude == *"PKB_CLAUDE_BIN=/home/agent/.local/share/claude/versions"* ]]'

envmcp="$(POCKET_CONCIERGE_MCP_VORSCHLAG="plaud:rolle-a,rolle-b:lesen" broker_env)"
check "broker.env: Vorschlag für MCP-Dienste übernommen" '[[ $envmcp == *"PKB_MCP_VORSCHLAG=plaud:rolle-a,rolle-b:lesen"* ]]'
envbad="$(POCKET_CONCIERGE_MCP_VORSCHLAG='plaud:a$(id)' broker_env)"
check "broker.env: Vorschlag mit fremden Zeichen nicht übernommen" '[[ $envbad != *PKB_MCP_VORSCHLAG* ]]'
check "broker.env: ohne Vorschlag keine Zeile" '[[ $envtext != *PKB_MCP_VORSCHLAG* ]]'
envbulk="$(POCKET_CONCIERGE_GITHUB_BULK_EXCLUDE="owner/privat, owner/zweites" broker_env)"
check "broker.env: Ausnahmen des Sammel-Eintrags übernommen (Spec 070)" '[[ $envbulk == *"PKB_GITHUB_BULK_EXCLUDE=owner/privat, owner/zweites"* ]]'
envbulkbad="$(POCKET_CONCIERGE_GITHUB_BULK_EXCLUDE='owner/a$(id)' broker_env 2>/dev/null)"
check "broker.env: Ausnahmen mit fremden Zeichen nicht übernommen" '[[ $envbulkbad != *PKB_GITHUB_BULK_EXCLUDE* ]]'
check "broker.env: ohne Ausnahmen keine Zeile" '[[ $envtext != *PKB_GITHUB_BULK_EXCLUDE* ]]'

# ---------- Statuszeile: MCP-Dienste (Spec 059) ----------
mkdir -p "$W/bin2" "$W/run"
printf '#!/usr/bin/env bash\necho active\n' > "$W/bin2/systemctl"
chmod +x "$W/bin2/systemctl"
BROKER_RUN="$W/run"
printf '%s' '{"vault":"ready","locked":false,"open_requests":0,"active_grants":1,"hardening":false,"audit_ok":true,"mcp":{"total":2,"connected":1,"reconnect":1}}' > "$W/run/status.json"
st="$(PATH="$W/bin2:$PATH" broker_status_line)"
check "Status: Zeile MCP mit verbunden und neu verbinden" '[[ $st == *"MCP:     1 von 2 Dienst(en) verbunden, NEU VERBINDEN nötig: 1"* ]]'
printf '%s' '{"vault":"ready","locked":false,"open_requests":0,"active_grants":1,"hardening":false,"audit_ok":true,"mcp":{"total":0,"connected":0,"reconnect":0}}' > "$W/run/status.json"
st="$(PATH="$W/bin2:$PATH" broker_status_line)"
check "Status: ohne MCP-Dienste keine Zeile" '[[ $st != *MCP* ]]'
printf '%s' '{"vault":"ready","locked":false,"open_requests":0,"active_grants":0,"hardening":false,"audit_ok":true,"claude":{"state":"gueltig","expires":1830000000,"days":100}}' > "$W/run/status.json"
st="$(PATH="$W/bin2:$PATH" broker_status_line)"
check "Status: Claude-Anmeldung gültig bis" '[[ $st == *"Claude:  Anmeldung gültig bis 2027-12-"* ]]'
printf '%s' '{"vault":"ready","locked":false,"open_requests":0,"active_grants":0,"hardening":false,"audit_ok":true,"claude":{"state":"bald","expires":1830000000,"days":3}}' > "$W/run/status.json"
st="$(PATH="$W/bin2:$PATH" broker_status_line)"
check "Status: Claude-Anmeldung läuft bald ab" '[[ $st == *"läuft bald ab"*"noch 3 Tage"* ]]'
printf '%s' '{"vault":"ready","locked":false,"open_requests":0,"active_grants":0,"hardening":false,"audit_ok":true,"claude":{"state":"fehlt"}}' > "$W/run/status.json"
st="$(PATH="$W/bin2:$PATH" broker_status_line)"
check "Status: Claude-Anmeldung nicht eingetragen" '[[ $st == *"nicht eingetragen"* ]]'
check "Status: volle Anmeldung fehlt → keine Zeile" '[[ $st != *"(voll)"* ]]'
printf '%s' '{"vault":"ready","locked":false,"open_requests":0,"active_grants":0,"hardening":false,"audit_ok":true,"claude":{"state":"fehlt"},"claude_full":{"state":"gueltig","expires":1830000000,"days":20,"subscription":"max"}}' > "$W/run/status.json"
st="$(PATH="$W/bin2:$PATH" broker_status_line)"
check "Status: volle Anmeldung gültig bis, Abo (Spec 062)" '[[ $st == *"Claude:  Anmeldung (voll) gültig bis 2027-12-"*", Abo max"* ]]'
printf '%s' '{"vault":"ready","locked":false,"open_requests":0,"active_grants":0,"hardening":false,"audit_ok":true,"claude_full":{"state":"bald","expires":1830000000,"days":3,"subscription":""}}' > "$W/run/status.json"
st="$(PATH="$W/bin2:$PATH" broker_status_line)"
check "Status: volle Anmeldung läuft bald ab" '[[ $st == *"Anmeldung (voll) läuft bald ab"*"noch 3 Tage"*"volle Anmeldung"* ]]'
check "Rollen-Unit: pocket-mcp einrichten vor dem Start, Fehler erlaubt" \
  'grep -qx "ExecStartPre=-/usr/local/bin/pocket-mcp einrichten --warte 5" "$REPO/host/systemd/pocket-role@.service"'

# ---------- Spec 069: Schlüssel zum Bezeugen von Inbox-Absendern ----------
BROKER_DATA="$W/attest-data" BROKER_ATTEST_PUB="$W/etc/inbox-attest.pub"
broker_attest_key
check "Bezeugen: privater Schlüssel 0600" '[[ $(stat -c %a "$BROKER_DATA/inbox-attest.key") == 600 ]]'
check "Bezeugen: Datenordner 0700" '[[ $(stat -c %a "$BROKER_DATA") == 700 ]]'
check "Bezeugen: öffentlicher Schlüssel 0644, passt zum privaten" \
  '[[ $(stat -c %a "$BROKER_ATTEST_PUB") == 644 ]] && cmp -s <(openssl pkey -in "$BROKER_DATA/inbox-attest.key" -pubout) "$BROKER_ATTEST_PUB"'
check "Bezeugen: kein privater Teil im öffentlichen" '! grep -q PRIVATE "$BROKER_ATTEST_PUB"'
before="$(sha256sum "$BROKER_DATA/inbox-attest.key")"
rm -f "$BROKER_ATTEST_PUB"
broker_attest_key
check "Bezeugen: zweiter Lauf behält den Schlüssel, stellt den öffentlichen wieder her" \
  '[[ $(sha256sum "$BROKER_DATA/inbox-attest.key") == "$before" && -s $BROKER_ATTEST_PUB ]]'
check "Bezeugen: setup_broker erzeugt den Schlüssel vor dem Start" \
  'awk "/^setup_broker\\(\\)/,/^}/" "$REPO/host/lib/broker.sh" | grep -q "^  broker_attest_key"'

# ---------- Ergebnis ----------
if ((fails)); then
  [[ -r $W/warn.log ]] && { echo "--- Warnungen"; cat "$W/warn.log"; }
  printf '\n%d Fehler\n' "$fails"
  exit 1
fi
printf '\nAlle Prüfungen bestanden.\n'
