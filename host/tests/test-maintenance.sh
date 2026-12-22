#!/usr/bin/env bash
# Test für pocket-maintenance und pocket-status mit Attrappen für claude,
# systemctl, tmux und pocket-inbox. Braucht keinen Server und kein root.
#
#   bash host/tests/test-maintenance.sh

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
fake="$WORK/fake"
calls="$WORK/calls"
mkdir -p "$home/.local/bin" "$home/.local/state/pocket-concierge" "$fake" \
  "$home/roles/concierge/inbox" "$home/roles/bauen/inbox"

cat > "$WORK/env" <<EOF
POCKET_CONCIERGE_USER=$(id -un)
POCKET_CONCIERGE_ROLES="concierge bauen"
EOF

# claude: Version aus Datei, "update" setzt die neue Version
cat > "$home/.local/bin/claude" <<EOF
#!/usr/bin/env bash
case \$1 in
  --version) echo "\$(cat "$WORK/installed") (Claude Code)" ;;
  update) echo update >> "$calls"; [[ -f "$WORK/next" ]] && mv "$WORK/next" "$WORK/installed" ;;
esac
EOF
# systemctl: Aufrufe protokollieren; is-active laut Datei inactive-<unit>
cat > "$fake/systemctl" <<EOF
#!/usr/bin/env bash
case \$1 in
  is-active) unit="\${@: -1}"; [[ -f "$WORK/inactive-\$unit" ]] && { echo inactive; exit 3; }; echo active; exit 0 ;;
  show)
        if [[ \$2 == pocket-role@* ]]; then cat "$WORK/show-\$2" 2>/dev/null; else echo "Sun 2026-11-29 04:37:12 CET"; fi ;;
  *) echo "systemctl \$*" >> "$calls" ;;
esac
EOF
# tmux: Bildschirminhalt aus Datei pane-<rolle>
cat > "$fake/tmux" <<EOF
#!/usr/bin/env bash
role="\${@: -1}"
cat "$WORK/pane-\$role" 2>/dev/null
EOF
cat > "$fake/pocket-inbox" <<EOF
#!/usr/bin/env bash
echo "pocket-inbox \$*" >> "$calls"
EOF
# pocket-quota: Nachtwartung erlaubt, außer quota-blocked existiert (Pause oder Sparbetrieb, Spec 003)
cat > "$fake/pocket-quota" <<EOF
#!/usr/bin/env bash
echo "pocket-quota \$*" >> "$calls"
if [[ \$1 == nightly-allowed && -f "$WORK/quota-blocked" ]]; then
  echo "Quota-Pause: Nachtwartung entfällt heute"
  exit 1
fi
exit 0
EOF
chmod +x "$home/.local/bin/claude" "$fake"/*
ln -s "$BIN/pocket-maintenance" "$fake/pocket-maintenance"

export PATH="$fake:$PATH"
export POCKET_CONCIERGE_ENV_FILE="$WORK/env" POCKET_CONCIERGE_HOME="$home"
export POCKET_CONCIERGE_REBOOT_FLAG="$WORK/reboot-required" MAINT_LOCK="$WORK/lock"
export MAINT_BUSY_RETRIES=1 MAINT_BUSY_DELAY=0 MAINT_BUSY_WINDOW=300

state="$home/.local/state/pocket-concierge"
pm() { "$BIN/pocket-maintenance" "$@" > "$WORK/out" 2>&1; }
reset() { rm -f "$calls" "$WORK"/pane-* "$WORK"/inactive-* "$WORK/next" "$WORK/reboot-required" "$state/maintenance-postponed-until"; touch "$calls"; }
history_of() { printf '%s/.claude/projects/%s' "$home" "$(printf '%s' "$home/roles/$1" | sed 's#[^A-Za-z0-9]#-#g')"; }

echo "## Verschiebung"
reset
pm --postpone "+2 days"; check "postpone relativ" "grep -q 'verschoben bis' '$WORK/out' && [[ -s '$state/maintenance-postponed-until' ]]"
pm --status; check "status zeigt Verschiebung" "grep -q 'Wartung verschoben bis' '$WORK/out'"
pm --resume; check "resume" "grep -q 'aufgehoben' '$WORK/out' && [[ ! -e '$state/maintenance-postponed-until' ]]"
pm --postpone "2000-01-01"; check "vergangener Zeitpunkt abgelehnt (Exit 2)" "[[ \$? -eq 2 ]]"
pm --postpone "kein datum"; check "unlesbarer Zeitpunkt abgelehnt (Exit 2)" "[[ \$? -eq 2 ]]"
pm --postpone; check "fehlender Zeitpunkt abgelehnt" "[[ \$? -eq 2 ]]"
past_hm="$(date -d '-1 hour' +%H:%M)"
pm --postpone "$past_hm"; check "reine Uhrzeit meint nächstes Vorkommen" "(( \$(cat '$state/maintenance-postponed-until') > \$(date +%s) ))"
echo $(( $(date +%s) - 10 )) > "$state/maintenance-postponed-until"
pm --status; check "abgelaufene Verschiebung wirkt nicht und wird gelöscht" "grep -q 'normaler Plan' '$WORK/out' && [[ ! -e '$state/maintenance-postponed-until' ]]"

echo "## Update und Neustarts"
reset
echo 1.0.0 > "$WORK/installed"; echo 1.0.1 > "$WORK/next"
echo 1.0.0 > "$state/version-concierge"; echo 1.0.0 > "$state/version-bauen"
pm run
check "claude update aufgerufen" "grep -q '^update' '$calls'"
check "beide Rollen neu gestartet" "grep -q 'restart pocket-role@concierge' '$calls' && grep -q 'restart pocket-role@bauen' '$calls'"
check "alte und neue Version im Protokoll" "grep -q 'concierge: Neustart 1.0.0 → 1.0.1' '$WORK/out'"

reset
echo 1.0.1 > "$state/version-concierge"; echo 1.0.1 > "$state/version-bauen"
pm run; check "gleiche Version: kein Neustart" "! grep -q restart '$calls'"

reset
rm -f "$state/version-bauen"
pm run; check "unbekannte Version: Neustart" "grep -q 'restart pocket-role@bauen' '$calls' && ! grep -q 'restart pocket-role@concierge' '$calls'"

reset
echo 1.0.0 > "$state/version-bauen"
echo "✻ Working… (esc to interrupt)" > "$WORK/pane-bauen"
pm run; check "beschäftigt (Anzeige): kein Neustart, auf nächste Nacht" "! grep -q restart '$calls' && grep -q 'nächste Nacht verschoben: bauen' '$WORK/out'"

reset
mkdir -p "$(history_of bauen)"; touch "$(history_of bauen)/s.jsonl"
pm run; check "beschäftigt (frischer Verlauf): kein Neustart" "! grep -q restart '$calls'"
touch -d '-1 hour' "$(history_of bauen)/s.jsonl"
pm run; check "alter Verlauf: Neustart" "grep -q 'restart pocket-role@bauen' '$calls'"

reset
touch "$WORK/inactive-pocket-role@bauen.service"
pm run; check "nicht laufende Rolle: kein Neustart" "! grep -q restart '$calls'"

reset
pm --postpone "+1 day"
pm run; check "verschoben: kein Update, kein Neustart" "! grep -q update '$calls' && ! grep -q restart '$calls' && grep -q 'Verschoben bis' '$WORK/out'"

echo "## Reboot"
reset
pm reboot; check "ohne Markierung kein Reboot" "! grep -q reboot '$calls'"
touch "$WORK/reboot-required"
pm reboot; check "mit Markierung Reboot" "grep -q 'systemctl reboot' '$calls'"
reset; touch "$WORK/reboot-required"
echo "(esc to interrupt)" > "$WORK/pane-concierge"
pm reboot; check "beschäftigt: Reboot auf nächste Nacht" "! grep -q 'systemctl reboot' '$calls' && grep -q 'nächste Nacht' '$WORK/out'"
reset; touch "$WORK/reboot-required"
pm --postpone "+1 day"
pm reboot; check "verschoben: kein Reboot" "! grep -q 'systemctl reboot' '$calls'"

echo "## Nachtwartung"
reset
pm nightly; check "Auftrag an den Concierge" "grep -q 'pocket-inbox --to concierge --from concierge --kind nightly Nachtwartung' '$calls'"
pm --postpone "+1 day"
pm nightly; check "Nachtwartung läuft auch bei Verschiebung" "[[ \$(grep -c 'pocket-inbox' '$calls') -eq 2 ]]"
touch "$WORK/quota-blocked"
pm nightly; check "Quota-Pause oder Sparbetrieb: keine Nachtwartung, nur Protokoll" "[[ \$(grep -c 'pocket-inbox' '$calls') -eq 2 ]] && grep -q 'entfällt heute' '$WORK/out'"
rm -f "$WORK/quota-blocked"

echo "## Neustart, sobald frei (Spec 059)"
reset
pm restart-idle bauen; check "restart-idle: freie Rolle neu gestartet" "grep -q 'restart pocket-role@bauen' '$calls'"
reset
echo "esc to interrupt" > "$WORK/pane-bauen"
pm restart-idle bauen concierge
check "restart-idle: beschäftigte Rolle nicht, freie schon" "! grep -q 'restart pocket-role@bauen' '$calls' && grep -q 'restart pocket-role@concierge' '$calls' && grep -q 'Noch beschäftigt' '$WORK/out'"
reset
touch "$WORK/inactive-pocket-role@bauen.service"
pm restart-idle bauen; check "restart-idle: gestoppte Rolle bleibt aus" "! grep -q 'restart' '$calls'"
reset
pm restart-idle fremd; check "restart-idle: unbekannte Rolle abgelehnt" "! grep -q restart '$calls' && grep -q 'Rolle unbekannt' '$WORK/out'"

echo "## Claude-Anmeldung aus dem Broker (Spec 061)"
export POCKET_CLAUDE_TOKEN_FILE="$WORK/claude-anmeldung.env"
soon=$(( $(date +%s) + 2 * 86400 )); later=$(( $(date +%s) + 30 * 86400 - 3600 ))  # 29 Tage 23 Std.: immer „noch 29 Tage“, auch wenn Status in derselben Sekunde läuft
reset
printf 'token\n' > "$state/auth-bauen"; printf 'login %s\n' "$later" > "$state/auth-concierge"
pm restart-idle --anmeldung bauen concierge
check "restart-idle --anmeldung: Rolle mit Token neu, gültige eigene Anmeldung bleibt" \
  "grep -q 'restart pocket-role@bauen' '$calls' && ! grep -q 'restart pocket-role@concierge' '$calls' && grep -q 'Claude-Anmeldung' '$WORK/out'"
reset
printf 'login %s\n' "$soon" > "$state/auth-bauen"; printf 'login %s\n' "$later" > "$state/auth-concierge"
pm restart-idle --anmeldung bauen concierge
check "restart-idle --anmeldung: ohne Kopie kein Wechsel" "! grep -q restart '$calls'"
echo "CLAUDE_CODE_OAUTH_TOKEN=x" > "$POCKET_CLAUDE_TOKEN_FILE"
pm restart-idle --anmeldung bauen concierge
check "restart-idle --anmeldung: eigene Anmeldung endet bald, Kopie da → Neustart" \
  "grep -q 'restart pocket-role@bauen' '$calls' && ! grep -q 'restart pocket-role@concierge' '$calls'"
reset
echo 1.0.1 > "$WORK/installed"; echo 1.0.1 > "$state/version-concierge"; echo 1.0.1 > "$state/version-bauen"
pm run
check "Nachtwartung: gleiche Version, aber Anmeldung endet bald → Neustart nur dort" \
  "grep -q 'restart pocket-role@bauen' '$calls' && ! grep -q 'restart pocket-role@concierge' '$calls' && grep -q 'endet bald' '$WORK/out'"
reset
printf 'token\n' > "$state/auth-bauen"
pm run; check "Nachtwartung: Rolle mit Token nicht jede Nacht neu" "! grep -q restart '$calls'"
rm -f "$POCKET_CLAUDE_TOKEN_FILE" "$state"/auth-*
unset POCKET_CLAUDE_TOKEN_FILE

echo "## Volle Claude-Anmeldung (Spec 062)"
reset
printf 'login %s\n' "$later" > "$state/auth-bauen"; printf 'token\n' > "$state/auth-concierge"
pm restart-idle --voll bauen concierge
check "restart-idle --voll: alle Rollen neu, auch mit gültiger alter Anmeldung" \
  "grep -q 'restart pocket-role@bauen' '$calls' && grep -q 'restart pocket-role@concierge' '$calls' && grep -q 'neue volle Claude-Anmeldung' '$WORK/out'"
rm -f "$state"/auth-*

echo "## Status"
reset
mkdir -p "$home/.local/share/claude/versions"
cp "$home/.local/bin/claude" "$home/.local/share/claude/versions/1.0.1"
ln -sfn "$home/.local/share/claude/versions/1.0.1" "$home/.local/bin/claude"
echo 1.0.0 > "$state/version-bauen"; echo 1.0.1 > "$state/version-concierge"
touch "$WORK/reboot-required"; pm --postpone "+3 days"
printf 'token\n' > "$state/auth-bauen"; printf 'login 1830000000\n' > "$state/auth-concierge"
"$BIN/pocket-status" > "$WORK/out" 2>&1
check "Status: Anmeldung je Rolle (Spec 061)" \
  "grep -q '^Anmeldung: concierge: eigene Anmeldung bis 2027-12-.., bauen: Token aus dem Broker' '$WORK/out'"
rm -f "$state/auth-concierge"
mkdir -p "$home/.claude"
printf '{"claudeAiOauth":{"refreshTokenExpiresAt":%s000,"refreshToken":"sk-ant-ort01-FAKEstatus0123456789"}}' "$later" > "$home/.claude/.credentials.json"
"$BIN/pocket-status" > "$WORK/out" 2>&1
check "Status: Rolle ohne Zustand → noch nicht erfasst (Spec 062)" \
  "grep -q 'concierge: noch nicht erfasst (seit Update nicht neu gestartet)' '$WORK/out' && ! grep -q ': ?' '$WORK/out'"
check "Status: Ende der vollen Anmeldung aus der Datei, ohne Wert" \
  "grep -q '^Claude-Anmeldung (voll): gültig bis .* (noch 29 Tage)$' '$WORK/out' && ! grep -q FAKEstatus '$WORK/out'"
printf '{"claudeAiOauth":{"refreshTokenExpiresAt":%s000}}' "$soon" > "$home/.claude/.credentials.json"
"$BIN/pocket-status" > "$WORK/out" 2>&1
check "Status: volle Anmeldung endet bald → Hinweis auf /broker/" "grep -q 'Claude-Anmeldung (voll): gültig bis .*Claude neu anmelden (volle Anmeldung' '$WORK/out'"
rm -f "$home/.claude/.credentials.json"
printf 'login 1830000000\n' > "$state/auth-concierge"
check "Status: veraltete Version sichtbar" "grep -Eq '^bauen .*1\.0\.0 \(installiert: 1\.0\.1\)' '$WORK/out'"
check "Status: aktuelle Version ohne Hinweis" "grep -Eq '^concierge .* 1\.0\.1$' '$WORK/out'"
check "Status: Verschiebung, Reboot, nächste Wartung" "grep -q 'Wartung verschoben bis' '$WORK/out' && grep -q 'Reboot ausstehend: ja' '$WORK/out' && grep -q 'Nächste Wartung: 2026-11-29' '$WORK/out'"

echo "## Status: Neustart-Schleife (Spec 063)"
printf 'NRestarts=7\nActiveEnterTimestamp=%s\n' "$(date -d '-40 seconds' '+%a %F %T %Z')" > "$WORK/show-pocket-role@bauen.service"
printf 'NRestarts=7\nActiveEnterTimestamp=%s\n' "$(date -d '-2 hours' '+%a %F %T %Z')" > "$WORK/show-pocket-role@concierge.service"
"$BIN/pocket-status" > "$WORK/out" 2>&1
check "Schleife in der Tabelle" "grep -Eq '^bauen +neustart-schleife \(7×\)' '$WORK/out'"
check "Warnzeile mit Hinweis auf tmux" "grep -q '^WARNUNG: bauen startet immer wieder neu (7 Neustarts, letzter Start vor [0-9]* s).*tmux -L pocket-bauen attach' '$WORK/out'"
check "lange Laufzeit trotz alter Neustarts → keine Schleife" "grep -Eq '^concierge +active ' '$WORK/out' && ! grep -q 'WARNUNG: concierge' '$WORK/out'"
printf 'NRestarts=2\nActiveEnterTimestamp=%s\n' "$(date -d '-40 seconds' '+%a %F %T %Z')" > "$WORK/show-pocket-role@bauen.service"
"$BIN/pocket-status" > "$WORK/out" 2>&1
check "wenige Neustarts → keine Schleife" "grep -Eq '^bauen +active ' '$WORK/out' && ! grep -q '^WARNUNG' '$WORK/out'"
printf 'NRestarts=9\nActiveEnterTimestamp=%s\n' "$(date -d '-10 seconds' '+%a %F %T %Z')" > "$WORK/show-pocket-role@bauen.service"
touch "$WORK/inactive-pocket-role@bauen.service"
"$BIN/pocket-status" > "$WORK/out" 2>&1
check "gestoppte Rolle → keine Schleife" "! grep -q 'neustart-schleife' '$WORK/out'"
rm -f "$WORK"/show-* "$WORK/inactive-pocket-role@bauen.service"

echo
if ((fails)); then echo "$fails Test(s) fehlgeschlagen"; exit 1; fi
echo "Alle Tests grün"
