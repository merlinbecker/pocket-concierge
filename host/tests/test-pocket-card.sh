#!/usr/bin/env bash
# shellcheck disable=SC2034  # out und rc liest check() per eval
# Test für pocket-card mit einer Attrappe für curl. Braucht keinen Server.
#
#   bash host/tests/test-pocket-card.sh

set -uo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CARD="$HERE/../bin/pocket-card"
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT

fails=0
ok() { printf 'ok   %s\n' "$1"; }
fail() { printf 'FAIL %s\n' "$1"; fails=$((fails + 1)); }
check() { if eval "$2"; then ok "$1"; else fail "$1"; fi; }

fake="$WORK/fake"
mkdir -p "$fake"
# curl: schreibt URL, Kopfzeilen-Datei, Body und Argumente mit; Antwort und Code aus Dateien
cat > "$fake/curl" <<EOF
#!/usr/bin/env bash
echo "\$*" > "$WORK/args"
while ((\$#)); do
  case \$1 in
    -H) [[ \$2 == @* ]] && cp "\${2#@}" "$WORK/headers"; shift 2 ;;
    --data-binary) cp "\${2#@}" "$WORK/body"; shift 2 ;;
    -w|--max-time) shift 2 ;;
    http*) echo "\$1" > "$WORK/url"; shift ;;
    *) shift ;;
  esac
done
[[ -f "$WORK/down" ]] && exit 7
printf '%s\n%s' "\$(cat "$WORK/response" 2>/dev/null || echo '{"ok":true,"cards":1}')" "\$(cat "$WORK/code" 2>/dev/null || echo 200)"
EOF
chmod +x "$fake/curl"
export PATH="$fake:$PATH"

cat > "$WORK/card.env" <<'EOF'
# Kommentar
PDC_CARD_TOKEN=aus-datei
PDC_URL=http://127.0.0.1:9123
EOF
export POCKET_CARD_ENV="$WORK/card.env"
unset PDC_CARD_TOKEN PDC_URL
# Umgebung isolieren: nie die echten Sockets des Servers (Kartenverteiler) erwischen
export PKK_ROLE_SOCKET="$WORK/karten-rolle.sock"
# Diese Tests rufen die echten Skripte (mit Attrappe für curl): nie mit der Variable aus einem pytest-Lauf
unset PYTEST_CURRENT_TEST

# 1. Karte von stdin, Token und URL aus card.env
out="$(echo '{"v":1,"title":"Hallo","elements":[]}' | "$CARD" --job abc123 2>&1)"; rc=$?
check "stdin: Exit 0" "[[ $rc -eq 0 ]]"
check "stdin: Meldung" "[[ \"\$out\" == 'Karte angenommen (1)' ]]"
check "stdin: URL mit Job" "[[ \$(cat \"$WORK/url\") == 'http://127.0.0.1:9123/internal/cards?job=abc123' ]]"
check "stdin: Token aus Datei im Header" "grep -qx 'X-Card-Token: aus-datei' \"$WORK/headers\""
check "stdin: JSON-Content-Type" "grep -qx 'Content-Type: application/json' \"$WORK/headers\""
check "stdin: Body unverändert" "grep -q '\"title\":\"Hallo\"' \"$WORK/body\""
check "Token nicht in den Argumenten" "! grep -q aus-datei \"$WORK/args\""

# 2. Text, Token aus der Umgebung
out="$(PDC_CARD_TOKEN=aus-env PDC_URL=http://127.0.0.1:7000 "$CARD" --job j-1 --text "Erledigt." 2>&1)"; rc=$?
check "text: Exit 0" "[[ $rc -eq 0 ]]"
check "text: Token aus Umgebung" "grep -qx 'X-Card-Token: aus-env' \"$WORK/headers\""
check "text: Content-Type text" "grep -q 'Content-Type: text/plain' \"$WORK/headers\""
check "text: Body" "[[ \$(cat \"$WORK/body\") == 'Erledigt.' ]]"
check "text: URL aus Umgebung" "[[ \$(cat \"$WORK/url\") == 'http://127.0.0.1:7000/internal/cards?job=j-1' ]]"

# 3. Datei, ohne Job
echo '[{"v":1,"title":"A","elements":[]}]' > "$WORK/karten.json"
"$CARD" "$WORK/karten.json" >/dev/null 2>&1; rc=$?
check "datei ohne job: Exit 0" "[[ $rc -eq 0 ]]"
check "datei ohne job: URL ohne Job" "[[ \$(cat \"$WORK/url\") == 'http://127.0.0.1:9123/internal/cards' ]]"

# 4. Fehler
"$CARD" --job 'x/../y' --text a >/dev/null 2>&1; rc=$?
check "ungültige Job-ID: Exit 2" "[[ $rc -eq 2 ]]"
echo "   " | "$CARD" --job a >/dev/null 2>&1; rc=$?
check "leerer Inhalt: Exit 2" "[[ $rc -eq 2 ]]"
"$CARD" --unbekannt >/dev/null 2>&1; rc=$?
check "unbekannte Option: Exit 2" "[[ $rc -eq 2 ]]"
echo '{"detail":"card token"}' > "$WORK/response"; echo 403 > "$WORK/code"
out="$("$CARD" --job a --text x 2>&1)"; rc=$?
check "abgelehnt: Exit 1" "[[ $rc -eq 1 ]]"
check "abgelehnt: Meldung mit Code" "[[ \"\$out\" == *'HTTP 403'* ]]"
rm -f "$WORK/response" "$WORK/code"
touch "$WORK/down"
"$CARD" --job a --text x >/dev/null 2>&1; rc=$?
check "Server aus: Exit 1" "[[ $rc -eq 1 ]]"
rm -f "$WORK/down"
POCKET_CARD_ENV="$WORK/fehlt" "$CARD" --job a --text x >/dev/null 2>&1; rc=$?
check "kein Token: Exit 1" "[[ $rc -eq 1 ]]"

# 5. Sperre gegen Live-Daten (Nachtrag Spec 039): unter pytest brechen pocket-card und pocket-inbox ab
rm -f "$WORK/url"
out="$(PYTEST_CURRENT_TEST="x.py::t (call)" "$CARD" --job a --text x 2>&1)"; rc=$?
check "pytest: pocket-card Exit 70" "[[ $rc -eq 70 ]]"
check "pytest: pocket-card Meldung" "[[ \"\$out\" == *'PYTEST_CURRENT_TEST'* ]]"
check "pytest: pocket-card ruft nichts auf" "[[ ! -f \"$WORK/url\" ]]"
mkdir -p "$WORK/home/roles/x/inbox"
out="$(HOME="$WORK/home" PYTEST_CURRENT_TEST="x.py::t (call)" "$HERE/../bin/pocket-inbox" --to x "Auftrag" 2>&1)"; rc=$?
check "pytest: pocket-inbox Exit 70" "[[ $rc -eq 70 ]]"
check "pytest: pocket-inbox legt nichts ab" "[[ -z \$(ls -A \"$WORK/home/roles/x/inbox\") ]]"
out="$(HOME="$WORK/home" "$HERE/../bin/pocket-inbox" --to x --from test "Auftrag" 2>&1)"; rc=$?
check "ohne pytest: pocket-inbox legt ab" "[[ $rc -eq 0 && \$(ls \"$WORK/home/roles/x/inbox\" | wc -l) -eq 1 ]]"

if ((fails)); then
  printf '\n%d Fehler\n' "$fails"
  exit 1
fi
printf '\nAlle Tests bestanden\n'
