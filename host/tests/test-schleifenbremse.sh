#!/usr/bin/env bash
# Test für die Schleifenbremse im Watcher (Spec 068): je Rollenpaar höchstens N Weckvorgänge im Fenster, darüber
# bleiben Nachrichten liegen und die Zielrolle wird nicht geweckt; einmal ein Hinweis an Journal und Concierge;
# Nutzer, Geräte und System werden nie gebremst; nach Ablauf des Fensters wird wieder geweckt; pocket-status zeigt es.
# Attrappen für tmux, pocket-quota und systemctl; echtes pocket-inbox im Test-Home. Kein Modell, kein Server.
#
#   bash host/tests/test-schleifenbremse.sh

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

cat > "$fake/tmux" <<EOF
#!/usr/bin/env bash
role="\${2#pocket-}"
case \$3 in
  has-session) exit 0 ;;
  send-keys) [[ \$6 == -l ]] && echo "wake \$role" >> "$calls" ;;
esac
exit 0
EOF
# pocket-quota: kein Limit, keine Pause, nichts unterbrochen, kein Plan
cat > "$fake/pocket-quota" <<'EOF'
#!/usr/bin/env bash
case $1 in is-interrupted|pending-resume) exit 1 ;; mode) echo normal ;; esac
exit 0
EOF
cat > "$fake/systemctl" <<'EOF'
#!/usr/bin/env bash
case $1 in is-active) exit 3 ;; show) echo "n/a" ;; esac
EOF
chmod +x "$fake"/*
ln -s "$BIN/pocket-inbox" "$fake/pocket-inbox"

export PATH="$fake:$PATH" HOME="$home" XDG_STATE_HOME="$home/.local/state"
export POCKET_CONCIERGE_ENV_FILE="$WORK/env" POCKET_CONCIERGE_HOME="$home" POCKET_CONCIERGE_ROLES="concierge bauen wissen"
# Spec 069: nie den echten Broker oder Schlüssel des Servers; Schlüssel nur im Abschnitt „Bezeugte Absender“
export POCKET_INBOX_ATTEST_SOCKET="$WORK/kein-broker.sock" POCKET_INBOX_ATTEST_PUB="$WORK/attest.pub"
export LIMIT_CHECK_DELAY=0 NUDGE_MIN_GAP=0 NUDGE_DEBOUNCE=0 POCKET_LOOP_BRAKE_MAX=3 POCKET_LOOP_BRAKE_WINDOW=1800

n=0
job() {   # an von  → Auftrag mit Absender im Kopf
  n=$((n + 1))
  printf -- '---\nid: t%s\nfrom: %s\nto: %s\npriority: normal\nreply_to: %s\n---\n\nText %s\n' "$n" "$2" "$1" "$2" "$n" \
    > "$home/roles/$1/inbox/t$n.md"
}
done_all() { mv "$home/roles/$1/inbox/"*.md "$home/roles/$1/inbox/done/" 2>/dev/null; return 0; }
watch_fn() {
  # shellcheck source=/dev/null  # host/bin/pocket-watch
  ( POCKET_WATCH_LIB=1 source "$BIN/pocket-watch"; "$@"; wait ) >> "$WORK/log" 2>&1
}
wakes() { grep -c "^wake $1\$" "$calls" 2>/dev/null || true; }
notices() { grep -l '^from: watch$' "$home/roles/concierge/inbox/"*.md "$home/roles/concierge/inbox/done/"*.md 2>/dev/null | wc -l; }
reset_all() {
  rm -rf "$state" "$calls" "$WORK/log"
  for r in concierge bauen wissen; do rm -f "$home/roles/$r/inbox/"*.md "$home/roles/$r/inbox/done/"*.md; done
  mkdir -p "$state"; touch "$calls" "$WORK/log"
}

echo "## Schleife bauen→concierge wird gebremst"
reset_all
for _ in 1 2 3; do job concierge bauen; watch_fn step 0 concierge; done_all concierge; done
check "drei Weckvorgänge bis zur Grenze" "[[ \$(wakes concierge) -eq 3 ]]"
job concierge bauen; watch_fn step 0 concierge
check "vierter Auftrag weckt nicht" "[[ \$(wakes concierge) -eq 3 ]]"
check "Auftrag bleibt in der Inbox" "grep -lq '^from: bauen' '$home/roles/concierge/inbox/'*.md"
check "Zustand: Paar aktiv" "grep -q '^bauen concierge [0-9]*\$' '$state/loop-brake-active'"
check "Journal: Hinweis" "grep -q 'Schleifenbremse aktiv: bauen→concierge' '$WORK/log'"
check "ein Hinweis an den Concierge" "[[ \$(notices) -eq 1 ]]"
mv "$home/roles/concierge/inbox/"*watch*.md "$home/roles/concierge/inbox/done/"
job concierge bauen; watch_fn step 0 concierge
check "weiter gebremst, kein zweiter Hinweis" "[[ \$(wakes concierge) -eq 3 && \$(notices) -eq 1 ]]"
check "Hinweis im Journal nur einmal" "[[ \$(grep -c 'Schleifenbremse aktiv: bauen→concierge' '$WORK/log') -eq 1 ]]"
check "keine Nachricht verloren" "[[ \$(grep -l '^from: bauen' '$home/roles/concierge/inbox/'*.md | wc -l) -eq 2 ]]"

echo "## pocket-status"
"$BIN/pocket-status" > "$WORK/out" 2>&1
check "Status zeigt die Bremse" "grep -q 'Schleifenbremse aktiv: bauen→concierge' '$WORK/out'"
check "Status ohne Inhalte" "! grep -q 'Text ' '$WORK/out'"

echo "## Andere Absender werden nie gebremst"
job concierge wissen; watch_fn step 0 concierge
check "anderes Rollenpaar weckt" "[[ \$(wakes concierge) -eq 4 ]]"
done_all concierge
job concierge bauen; job concierge web; watch_fn step 0 concierge
check "Nutzer (web) weckt trotz Bremse" "[[ \$(wakes concierge) -eq 5 ]]"
done_all concierge
job concierge bauen; job concierge eingang; watch_fn step 0 concierge
check "Eingang weckt trotz Bremse" "[[ \$(wakes concierge) -eq 6 ]]"
done_all concierge
job concierge bauen; job concierge concierge; watch_fn step 0 concierge
check "System (an sich selbst) weckt trotz Bremse" "[[ \$(wakes concierge) -eq 7 ]]"
done_all concierge
for _ in 1 2 3 4 5; do job bauen concierge; watch_fn step 0 bauen; done_all bauen; done
check "Gegenrichtung concierge→bauen hat ein eigenes Konto" "[[ \$(wakes bauen) -eq 3 ]]"

echo "## Fenster läuft ab"
reset_all
for _ in 1 2 3; do job concierge bauen; watch_fn step 0 concierge; done_all concierge; done
job concierge bauen; watch_fn step 0 concierge
rm -f "$home/roles/concierge/inbox/"*watch*.md
past=$(( $(date +%s) - 1900 ))
awk -v p="$past" '{ $1 = p; print }' "$state/loop-brake" > "$WORK/lb" && mv "$WORK/lb" "$state/loop-brake"
awk -v p="$past" '{ $3 = p; print }' "$state/loop-brake-active" > "$WORK/la" && mv "$WORK/la" "$state/loop-brake-active"
watch_fn step 2
check "Bremse gelöst (Journal)" "grep -q 'Schleifenbremse gelöst: bauen→concierge' '$WORK/log'"
check "liegende Aufträge wecken danach" "[[ \$(wakes concierge) -eq 4 ]]"
check "Zustand leer" "[[ ! -s '$state/loop-brake-active' ]]"
"$BIN/pocket-status" > "$WORK/out" 2>&1
check "Status ohne Bremse" "! grep -q 'Schleifenbremse' '$WORK/out'"

echo "## Bezeugte Absender (Spec 069)"
reset_all
openssl genpkey -algorithm ed25519 -out "$WORK/attest.key" 2>/dev/null
openssl pkey -in "$WORK/attest.key" -pubout -out "$WORK/attest.pub"
signed_job() {   # an von identität → Auftrag mit gültiger Zeile attest: (wie vom Broker)
  local f sha
  job "$1" "$2"
  f="$home/roles/$1/inbox/t$n.md"
  sha="$(sha256sum "$f" | cut -d' ' -f1)"
  printf 'pocket-inbox-attest-v1\nsender=%s\nto=%s\nid=t%s\nat=1\nsha256=%s\n' "$3" "$1" "$n" "$sha" > "$WORK/stmt"
  openssl pkeyutl -sign -inkey "$WORK/attest.key" -rawin -in "$WORK/stmt" -out "$WORK/sig"
  awk -v a="attest: v1 $3 1 $(base64 -w0 < "$WORK/sig")" 'NR > 1 && !d && /^---$/ { print a; d = 1 } { print }' "$f" > "$f.x"
  mv "$f.x" "$f"
}
for _ in 1 2 3; do job bauen web; watch_fn step 0 bauen; done_all bauen; done
job bauen web; watch_fn step 0 bauen
check "unbezeugtes web wird als eigenes Paar gebremst" "[[ \$(wakes bauen) -eq 3 ]] && grep -q '^unbezeugt bauen ' '$state/loop-brake-active'"
signed_job bauen web dienst:pocket-server; watch_fn step 0 bauen
check "bezeugter Dienst weckt trotz Bremse" "[[ \$(wakes bauen) -eq 4 ]]"
done_all bauen
for _ in 1 2 3 4; do signed_job bauen wissen rolle:wissen; watch_fn step 0 bauen; done_all bauen; done
check "bezeugte Rolle zählt als ihr Paar" "[[ \$(wakes bauen) -eq 7 ]] && grep -q '^wissen bauen ' '$state/loop-brake-active'"
signed_job bauen concierge dienst:pocket-maintenance; watch_fn step 0 bauen
check "bezeugter Dienst als concierge weckt" "[[ \$(wakes bauen) -eq 8 ]]"
rm -f "$WORK/attest.key" "$WORK/attest.pub"

echo "## Abschalten mit 0"
reset_all
for _ in 1 2 3 4 5; do job concierge bauen; POCKET_LOOP_BRAKE_MAX=0 watch_fn step 0 concierge; done_all concierge; done
check "ohne Bremse jedes Mal geweckt" "[[ \$(wakes concierge) -eq 5 ]]"
check "kein Zustand geschrieben" "[[ ! -s '$state/loop-brake' ]]"

echo
if ((fails)); then echo "$fails Test(s) fehlgeschlagen"; sed 's/^/  log: /' "$WORK/log"; exit 1; fi
echo "Alle Tests grün"
