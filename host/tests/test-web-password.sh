#!/usr/bin/env bash
# Test für pocket-web-password (abgekündigt, Nachtrag Spec 015): nur noch --status und --logout-all,
# beides an pocket-web-login weitergereicht (Attrappe).
#
#   bash host/tests/test-web-password.sh

set -uo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CMD="$HERE/../bin/pocket-web-password"
W="$(mktemp -d)"
trap 'rm -rf "$W"' EXIT

fails=0
ok() { printf 'ok   %s\n' "$1"; }
fail() { printf 'FAIL %s\n' "$1"; fails=$((fails + 1)); }

printf '#!/usr/bin/env bash\necho "login $*"\n' > "$W/login"
chmod +x "$W/login"
export POCKET_WEB_LOGIN_CMD="$W/login"

out="$("$CMD" --status 2>&1)"
if [[ $out == "login status" ]]; then ok "--status → pocket-web-login status"; else fail "--status ($out)"; fi
out="$("$CMD" --logout-all 2>&1)"
if [[ $out == "login logout-all" ]]; then ok "--logout-all → pocket-web-login logout-all"; else fail "--logout-all ($out)"; fi
for args in "" "--own" "--unlock"; do
  # shellcheck disable=SC2086  # leere Argumente absichtlich
  out="$("$CMD" $args 2>&1)"; rc=$?
  if [[ $rc == 2 && $out == *abgekündigt* && $out == *GitHub* ]]; then ok "'$args': abgekündigt, Exit 2"; else fail "'$args' ($rc) $out"; fi
done

if ((fails)); then printf '\n%d Fehler\n' "$fails"; exit 1; fi
printf '\nAlle Tests bestanden.\n'
