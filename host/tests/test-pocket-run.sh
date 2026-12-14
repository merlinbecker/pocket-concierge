#!/usr/bin/env bash
# Test für pocket-run (Spec 061): Wahl zwischen eigener Claude-Anmeldung (mit Remote Control) und dem Token
# aus dem Rechte-Broker (ohne Remote Control). Attrappe für claude, kein Netz, kein echtes HOME.
#
#   bash host/tests/test-pocket-run.sh

set -uo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BIN="$HERE/../bin"
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT

fails=0
ok() { printf 'ok   %s\n' "$1"; }
fail() { printf 'FAIL %s\n' "$1"; fails=$((fails + 1)); }
check() { if eval "$2"; then ok "$1"; else fail "$1"; fi; }

home="$WORK/home"
mkdir -p "$home/.local/bin" "$home/roles/bauen"
state="$home/.local/state/pocket-concierge"

# claude: "auth status --json" aus Datei (und merkt sich, ob das Token dabei in der Umgebung war), sonst Aufruf protokollieren
cat > "$home/.local/bin/claude" <<EOF
#!/usr/bin/env bash
if [[ \$1 == auth ]]; then
  echo "status-token=\${CLAUDE_CODE_OAUTH_TOKEN:+ja}" >> "$WORK/calls"
  cat "$WORK/auth.json" 2>/dev/null
  exit 0
fi
[[ \$1 == --version ]] && { echo "9.9.9 (Claude Code)"; exit 0; }
echo "start=\$* token=\${CLAUDE_CODE_OAUTH_TOKEN:+ja}" >> "$WORK/calls"
EOF
chmod +x "$home/.local/bin/claude"

iso() { date -u -d "@$1" +%Y-%m-%dT%H:%M:%S.000Z; }
run() { rm -f "$WORK/calls"; env -i HOME="$home" PATH="$PATH" "$@" bash "$BIN/pocket-run" bauen 2>"$WORK/err"; }
now=$(date +%s)

echo "## Ohne Token aus dem Broker"
printf '{"loggedIn":true,"authMethod":"claude.ai","loginExpiresAt":"%s"}' "$(iso $((now + 30 * 86400)))" > "$WORK/auth.json"
run
check "Remote Control wie bisher" "grep -q 'start=--remote-control bauen token=$' '$WORK/calls'"
check "Zustand: eigene Anmeldung mit Ende" "[[ \$(cat '$state/auth-bauen') =~ ^login\ [0-9]+$ ]]"

echo "## Token da, eigene Anmeldung gilt noch lange"
run CLAUDE_CODE_OAUTH_TOKEN=sk-ant-oat01-test
check "Abfrage der eigenen Anmeldung ohne Token" "grep -q '^status-token=$' '$WORK/calls'"
check "Remote Control, Token aus der Umgebung genommen" "grep -q 'start=--remote-control bauen token=$' '$WORK/calls'"
check "Zustand: login" "grep -q '^login ' '$state/auth-bauen'"

echo "## Token da, eigene Anmeldung endet in 2 Tagen"
printf '{"loggedIn":true,"authMethod":"claude.ai","loginExpiresAt":"%s"}' "$(iso $((now + 2 * 86400)))" > "$WORK/auth.json"
run CLAUDE_CODE_OAUTH_TOKEN=sk-ant-oat01-test
check "Token, ohne Remote Control" "grep -q '^start= token=ja$' '$WORK/calls'"
check "Zustand: token" "[[ \$(cat '$state/auth-bauen') == token ]]"
check "Hinweis im Terminal" "grep -q 'ohne Remote Control' '$WORK/err'"
run CLAUDE_CODE_OAUTH_TOKEN=sk-ant-oat01-test POCKET_CLAUDE_LOGIN_MARGIN_DAYS=1
check "Frist einstellbar" "grep -q 'start=--remote-control bauen token=$' '$WORK/calls'"

echo "## Token da, keine eigene Anmeldung"
printf '{"loggedIn":false}' > "$WORK/auth.json"
mkdir -p "$home/.claude/projects/$(printf '%s' "$home/roles/bauen" | sed 's#[^A-Za-z0-9]#-#g')"
touch "$home/.claude/projects/$(printf '%s' "$home/roles/bauen" | sed 's#[^A-Za-z0-9]#-#g')/s.jsonl"
run CLAUDE_CODE_OAUTH_TOKEN=sk-ant-oat01-test
check "Token mit --continue, ohne Remote Control" "grep -q '^start=--continue token=ja$' '$WORK/calls'"

echo "## Token da, Abfrage scheitert"
rm -f "$WORK/auth.json"
run CLAUDE_CODE_OAUTH_TOKEN=sk-ant-oat01-test
check "im Zweifel das Token (die Rolle arbeitet)" "grep -q 'token=ja$' '$WORK/calls' && [[ \$(cat '$state/auth-bauen') == token ]]"

echo "## Eigene Anmeldung ohne bekanntes Ende"
printf '{"loggedIn":true,"authMethod":"claude.ai","loginExpiresAt":null}' > "$WORK/auth.json"
run CLAUDE_CODE_OAUTH_TOKEN=sk-ant-oat01-test
check "Remote Control bleibt" "grep -q 'start=--continue --remote-control bauen token=$' '$WORK/calls' && [[ \$(cat '$state/auth-bauen') == login ]]"

echo
if ((fails)); then echo "$fails Test(s) fehlgeschlagen"; exit 1; fi
echo "Alle Tests grün"
