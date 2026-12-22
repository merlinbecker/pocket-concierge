#!/usr/bin/env bash
# Test für den Watcher mit pocket-quota (Spec 003): Reihe nach dem Reset, Anstoß für unterbrochene Rollen,
# Abbruch bei neuem Limit, Sparbetrieb, Quittung während der Pause, pocket-inbox --kind und pocket-status.
# Attrappen für tmux, pocket-card, pocket-inbox (im Watcher) und systemctl; synthetische Verläufe, kein Modell.
#
#   bash host/tests/test-quota.sh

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
state="$home/.local/state/pocket-concierge"
mkdir -p "$fake" "$state"
for r in concierge bauen wissen; do mkdir -p "$home/roles/$r/inbox/done" "$home/roles/$r/inbox/parked"; done

cat > "$WORK/env" <<EOF
POCKET_CONCIERGE_USER=$(id -un)
POCKET_CONCIERGE_ROLES="concierge bauen wissen"
EOF
: > "$WORK/quota.env"

# tmux: send-keys protokollieren; capture-pane aus pane-<rolle>; limit-on-<rolle> → nach dem Wecken Limit-Meldung
cat > "$fake/tmux" <<EOF
#!/usr/bin/env bash
role="\${2#pocket-}"
case \$3 in
  has-session) [[ -f "$WORK/nosession-\$role" ]] && exit 1; exit 0 ;;
  send-keys)
    if [[ \$6 == -l ]]; then
      echo "wake \$role \$7" >> "$calls"
      if [[ -f "$WORK/limit-on-\$role" ]]; then
        echo "You've hit your 5-hour limit · resets \$(cat "$WORK/limit-on-\$role") (UTC)" >> "$WORK/pane-\$role"
      fi
    fi ;;
  capture-pane) cat "$WORK/pane-\$role" 2>/dev/null ;;
esac
exit 0
EOF
cat > "$fake/pocket-card" <<EOF
#!/usr/bin/env bash
echo "pocket-card \$*" >> "$calls"
cat > /dev/null
EOF
cat > "$fake/systemctl" <<'EOF'
#!/usr/bin/env bash
case $1 in is-active) exit 3 ;; show) echo "n/a" ;; esac
EOF
chmod +x "$fake"/*
ln -s "$BIN/pocket-quota" "$fake/pocket-quota"
ln -s "$BIN/pocket-inbox" "$fake/pocket-inbox"
ln -s "$BIN/pocket-maintenance" "$fake/pocket-maintenance"

export PATH="$fake:$PATH" HOME="$home" XDG_STATE_HOME="$home/.local/state"
export POCKET_CONCIERGE_ENV_FILE="$WORK/env" POCKET_CONCIERGE_QUOTA_ENV="$WORK/quota.env" POCKET_CONCIERGE_HOME="$home"
export POCKET_CONCIERGE_REMIND_ENV="$WORK/remind.env" POCKET_CONCIERGE_ROLES="concierge bauen wissen" POCKET_CONCIERGE_TZ=UTC
export POCKET_QUOTA_CARD=0 LIMIT_CHECK_DELAY=0 POCKET_QUOTA_WAKE_GAP=0 NUDGE_MIN_GAP=0
unset POCKET_QUOTA_NOW LIMIT_PATTERN
# Spec 069: nie den echten Broker oder Schlüssel des Servers (pocket-inbox ist hier das echte Werkzeug)
export POCKET_INBOX_ATTEST_SOCKET="$WORK/kein-broker.sock" POCKET_INBOX_ATTEST_PUB="$WORK/kein-schluessel.pub"

iso() { date -u -d "@$1" +%Y-%m-%dT%H:%M:%S.000Z; }
proj() { local d; d="$home/.claude/projects/$(printf '%s' "$home/roles/$1" | sed 's#[^A-Za-z0-9]#-#g')"; mkdir -p "$d"; printf '%s\n' "$d"; }
reply() { printf '{"type":"assistant","timestamp":"%s","message":{"id":"m%s","model":"claude-opus-x","usage":{"input_tokens":1,"output_tokens":10}}}\n' "$(iso "$2")" "$RANDOM$2" >> "$(proj "$1")/s.jsonl"; }
limit() { printf '{"type":"assistant","timestamp":"%s","error":"rate_limit","isApiErrorMessage":true,"apiError":"usage_limit_reached","quotaLimits":{"status":"rejected","resetsAt":%s,"rateLimitType":"five_hour"},"message":{"model":"<synthetic>","content":[{"type":"text","text":"You'"'"'ve hit your 5-hour limit"}]}}\n' "$(iso "$2")" "$3" >> "$(proj "$1")/s.jsonl"; }
job() {   # rolle name alter-in-s priorität [from]
  local f="$home/roles/$1/inbox/$2.md"
  printf -- '---\nid: %s\nfrom: %s\nto: %s\ncreated: %s\npriority: %s\nreply_to: concierge\n---\n\n%s\n' \
    "$2" "${5:-concierge}" "$1" "$(date --iso-8601=seconds -d "@$(( $(date +%s) - $3 ))")" "$4" "${6:-geheim}" > "$f"
}
reset_all() {
  rm -rf "$state" "$home/.claude" "$WORK"/pane-* "$WORK"/limit-on-* "$WORK"/nosession-* "$calls"
  for r in concierge bauen wissen; do rm -f "$home/roles/$r/inbox/"*.md "$home/roles/$r/inbox/parked/"*.md; done
  mkdir -p "$state"; touch "$calls"
}
watch_fn() {   # Watcher-Funktionen in einer Subshell ausführen
  # shellcheck source=/dev/null  # host/bin/pocket-watch
  ( POCKET_WATCH_LIB=1 source "$BIN/pocket-watch"; "$@"; wait ) >> "$WORK/log" 2>&1
}
wakes() { grep '^wake' "$calls" | awk '{print $2}' | paste -sd ' ' -; }
now="$(date +%s)"

echo "## Reihe nach dem Reset"
reset_all
job concierge u 600 dringend
job wissen n 7200 normal
reply bauen $(( now - 20000 )); limit bauen $(( now - 10000 )) $(( now - 300 ))
POCKET_QUOTA_NOW=$(( now - 9000 )) pocket-quota scan    # Limit während der Pause erkannt
check "Pause vorbei, Fortsetzung ausstehend" "pocket-quota pending-resume"
watch_fn step 2
check "Reihenfolge: dringend, unterbrochen (älter), normal" "[[ \$(wakes) == 'concierge bauen wissen' ]]"
check "unterbrochene Rolle bekommt den Anstoß" "grep -q '^wake bauen Das Limit ist zurückgesetzt' '$calls'"
check "andere bekommen die normale Nachricht" "grep -q '^wake concierge Neue oder offene Aufträge' '$calls'"
check "Fortsetzung vermerkt, Markierung gelöscht" "! pocket-quota pending-resume && ! pocket-quota is-interrupted bauen"
: > "$calls"
watch_fn step 2
check "zweiter Durchlauf: Anstoß nicht wiederholt" "! grep -q 'Das Limit ist zurückgesetzt' '$calls'"

echo "## Abbruch bei neuem Limit"
reset_all
job concierge u 600 dringend
job wissen n 7200 normal
limit bauen $(( now - 10000 )) $(( now - 300 ))
POCKET_QUOTA_NOW=$(( now - 9000 )) pocket-quota scan
echo "11:59pm" > "$WORK/limit-on-concierge"
watch_fn step 2
check "nur die erste Rolle geweckt" "[[ \$(wakes) == concierge ]]"
check "neue Pause aus der Meldung" "[[ -s '$state/paused-until' ]] && (( \$(cat '$state/paused-until') > \$(date +%s) ))"
check "Abbruch im Protokoll" "grep -q 'Reihe nach concierge abgebrochen' '$WORK/log'"

echo "## Während der Pause"
: > "$calls"
job concierge w 10 normal web "Eingabe vom Gerät (Job job-7, Text):"
watch_fn nudge concierge
watch_fn step 0 concierge
watch_fn step 2
check "niemand geweckt" "! grep -q '^wake' '$calls'"
check "Web-Auftrag einmal quittiert" "[[ \$(grep -c 'pocket-card --job job-7 --text Quota-Pause bis' '$calls') -eq 1 ]]"

echo "## Ohne Aufträge"
reset_all
limit wissen $(( now - 10000 )) $(( now - 300 ))
reply wissen $(( now - 5000 ))
POCKET_QUOTA_NOW=$(( now - 9000 )) pocket-quota scan
watch_fn step 2
check "niemand geweckt, Leerlauf" "! grep -q '^wake' '$calls' && grep -q 'niemand geweckt' '$WORK/log'"

echo "## Sparbetrieb"
reset_all
mkdir -p "$state/quota"
printf '{"ts":%s,"seven_day":{"pct":96,"resets_at":%s},"five_hour":{"pct":10,"resets_at":%s}}\n' "$now" $(( now + 86400 )) $(( now + 3600 )) > "$state/quota/rate-concierge.json"
job wissen n 600 normal
job bauen u 300 dringend
watch_fn nudge wissen
watch_fn nudge bauen
check "normal nicht geweckt, dringend schon" "[[ \$(wakes) == bauen ]] && grep -q 'wissen: Sparbetrieb' '$WORK/log'"

echo "## Takt weckt unterbrochene Rolle ohne Auftrag"
reset_all
reply bauen $(( now - 20000 )); limit bauen $(( now - 10000 )) $(( now - 9000 ))
watch_fn step 2
check "Anstoß ohne Inbox-Datei" "grep -q '^wake bauen Das Limit ist zurückgesetzt' '$calls'"
reset_all
reply bauen $(( now - 20000 )); limit bauen $(( now - 10000 )) $(( now - 9000 ))
touch "$WORK/nosession-bauen"
watch_fn step 2
check "ohne Sitzung bleibt die Rolle unterbrochen" "pocket-quota is-interrupted bauen"

echo "## pocket-inbox --kind"
out="$(cd "$home/roles/concierge" && pocket-inbox --to wissen "x")"
check "Standard kind: inbox" "grep -qx 'kind: inbox' '$out'"
out="$(pocket-inbox --to concierge --from web "x")"
check "from web: kind web" "grep -qx 'kind: web' '$out'"
out="$(pocket-inbox --to concierge --from concierge --kind nightly "x")"
check "--kind nightly" "grep -qx 'kind: nightly' '$out'"
pocket-inbox --to concierge --kind foo "x" >/dev/null 2>&1
check "unbekannte Art abgelehnt (Exit 2)" "[[ \$? -eq 2 ]]"

echo "## pocket-status und Nachtwartung"
reset_all
limit bauen $(( now - 60 )) $(( now + 3600 ))
reply concierge $(( now - 100 ))
"$BIN/pocket-status" > "$WORK/out" 2>&1
check "Status: Pause mit Art und Auslöser" "grep -q 'Quota-Pause bis .*5-Stunden-Fenster, ausgelöst von bauen, Zeit aus dem Verlauf' '$WORK/out'"
check "Status: Verbrauch nicht verfügbar, Anteile geschätzt" "grep -q 'Verbrauch nicht verfügbar' '$WORK/out' && grep -q 'Anteile 24 h (Schätzung): concierge 100 %' '$WORK/out'"
check "Status ohne Inhalte" "! grep -qi 'geheim' '$WORK/out'"
"$BIN/pocket-maintenance" nightly > "$WORK/out" 2>&1
check "Nachtwartung entfällt bei Pause" "grep -q 'entfällt heute' '$WORK/out' && ! ls '$home/roles/concierge/inbox/'*.md >/dev/null 2>&1"
pocket-quota resume >/dev/null
"$BIN/pocket-maintenance" nightly > "$WORK/out" 2>&1
check "Nachtwartung ohne Pause: Auftrag mit kind nightly, Start vermerkt" "grep -lq 'kind: nightly' '$home/roles/concierge/inbox/'*.md && jq -e '.nightly.file' '$state/quota/state.json' >/dev/null"

echo "## Weck-Nachricht nennt unbezeugte Aufträge (Spec 069)"
reset_all
job bauen a 60 normal concierge
watch_fn nudge bauen
check "ohne öffentlichen Schlüssel: kein Zusatz" "grep -q '^wake bauen Neue oder offene' '$calls' && ! grep -q 'Achtung' '$calls'"
reset_all
openssl genpkey -algorithm ed25519 -out "$WORK/k.pem" 2>/dev/null
openssl pkey -in "$WORK/k.pem" -pubout -out "$WORK/kein-schluessel.pub"
job bauen a 60 normal concierge
job bauen b 60 normal concierge
watch_fn nudge bauen
check "mit Schlüssel: Zahl der unbezeugten Aufträge" "grep -q '^wake bauen Neue oder offene .*Achtung: 2 Auftrag/Aufträge ohne bezeugten Absender' '$calls'"
rm -f "$WORK/k.pem" "$WORK/kein-schluessel.pub"

echo
if ((fails)); then echo "$fails Test(s) fehlgeschlagen"; sed 's/^/  log: /' "$WORK/log"; exit 1; fi
echo "Alle Tests grün"
