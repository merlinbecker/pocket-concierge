#!/usr/bin/env bash
# Test für das Wecken im Watcher (Spec 072): Der echte pocket-watch läuft mit echtem inotifywait gegen Inboxen im
# Test-Home. Aufträge, die während der Sammelzeit oder kurz nach dem Wecken kommen, dürfen nicht untergehen.
# Attrappen für tmux und pocket-quota. Kein Modell, kein Server.
#
#   bash host/tests/test-wecken.sh

set -uo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BIN="$HERE/../bin"
WORK="$(mktemp -d)"
watch_pid=""
stop_watch() {
  [[ -n $watch_pid ]] || return 0
  kill -- "-$watch_pid" 2>/dev/null
  wait "$watch_pid" 2>/dev/null
  watch_pid=""
}
trap 'stop_watch; rm -rf "$WORK"' EXIT

command -v inotifywait >/dev/null || { echo "inotifywait fehlt (Paket inotify-tools)"; exit 1; }

fails=0
ok() { printf 'ok   %s\n' "$1"; }
fail() { printf 'FAIL %s\n' "$1"; fails=$((fails + 1)); }
check() { if eval "$2"; then ok "$1"; else fail "$1"; fi; }

home="$WORK/home"
fake="$WORK/fake"
calls="$WORK/calls"
mkdir -p "$fake" "$home/.local/state/pocket-concierge"
for r in concierge bauen wissen; do mkdir -p "$home/roles/$r/inbox/done"; done
touch "$calls"

cat > "$fake/tmux" <<EOF
#!/usr/bin/env bash
role="\${2#pocket-}"
[[ \$3 == send-keys && \$6 == -l ]] && echo "wake \$role" >> "$calls"
exit 0
EOF
# pocket-quota: kein Limit, keine Pause, kein Plan (der Takt rettet hier also nichts)
cat > "$fake/pocket-quota" <<'EOF'
#!/usr/bin/env bash
case $1 in is-interrupted|pending-resume) exit 1 ;; mode) echo normal ;; esac
exit 0
EOF
chmod +x "$fake"/*
ln -s "$BIN/pocket-inbox" "$fake/pocket-inbox"

export PATH="$fake:$PATH" HOME="$home" XDG_STATE_HOME="$home/.local/state"
export POCKET_CONCIERGE_ROLES="concierge bauen wissen" POCKET_INBOX_ATTEST_PUB="$WORK/kein.pub"
export POCKET_INBOX_ATTEST_SOCKET="$WORK/kein-broker.sock" LIMIT_CHECK_DELAY=0 NUDGE_DEBOUNCE=1 WATCH_TICK=600

n=0
job() {   # an  → neuer Auftrag, per mv wie von pocket-inbox
  n=$((n + 1))
  printf -- '---\nid: t%s\nfrom: web\nto: %s\npriority: normal\n---\n\nText\n' "$n" "$1" > "$WORK/t$n"
  mv "$WORK/t$n" "$home/roles/$1/inbox/t$n.md"
}
wakes() { grep -c "^wake $1\$" "$calls" || true; }
wait_for() {   # höchstens 10 s auf eine Bedingung warten
  local _
  for _ in {1..100}; do eval "$1" && return 0; sleep 0.1; done
  return 1
}
start_watch() {
  stop_watch
  rm -f "$home"/roles/*/inbox/*.md
  : > "$calls"
  setsid "$BIN/pocket-watch" > "$WORK/log" 2>&1 &
  watch_pid=$!
  wait_for "pgrep -g $watch_pid -x inotifywait >/dev/null" || fail "inotifywait läuft nicht"
  sleep 0.5
}

echo "## Fast gleichzeitige Aufträge an drei Rollen"
export NUDGE_MIN_GAP=60
start_watch
job concierge
sleep 0.4   # die anderen kommen in der Sammelzeit des ersten
job bauen; job wissen
check "alle drei Rollen geweckt" "wait_for '[[ \$(wakes concierge) -eq 1 && \$(wakes bauen) -eq 1 && \$(wakes wissen) -eq 1 ]]'"
sleep 1.5
check "jede nur einmal" "[[ \$(wc -l < '$calls') -eq 3 ]]"

echo "## Neuer Auftrag kurz nach dem Wecken wartet nur MIN_GAP, nicht bis zum Takt"
export NUDGE_MIN_GAP=4
start_watch
job bauen
check "erster Auftrag weckt" "wait_for '[[ \$(wakes bauen) -eq 1 ]]'"
sleep 1.1
job bauen
sleep 1.5
check "innerhalb von MIN_GAP nicht erneut" "[[ \$(wakes bauen) -eq 1 ]]"
check "danach geweckt" "wait_for '[[ \$(wakes bauen) -eq 2 ]]'"

echo "## Liegengebliebenes ohne Neues weckt nicht ständig"
sleep 5
check "kein weiteres Wecken" "[[ \$(wakes bauen) -eq 2 ]]"

echo "## inotifywait stirbt: neuer Versuch"
pkill -g "$watch_pid" -x inotifywait
check "Hinweis im Journal" "wait_for \"grep -q 'inotifywait beendet' '$WORK/log'\""

stop_watch
if ((fails)); then echo "$fails Fehler"; cat "$WORK/log"; exit 1; fi
echo "alle Tests grün"
