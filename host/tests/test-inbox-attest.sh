#!/usr/bin/env bash
# shellcheck disable=SC2034  # out und rc liest check() per eval
# Test für den bezeugten Absender (Spec 069): pocket-inbox gegen einen kleinen Broker am Unix-Socket, der mit dem
# echten Modul broker/pocket_broker/attest.py und echtem openssl unterschreibt; die Identität des Aufrufers gibt
# der Test vor (Datei "who"), wie sie der echte Broker aus der cgroup liest. Dazu pocket-inbox verify.
#
#   bash host/tests/test-inbox-attest.sh

set -uo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
INBOX="$HERE/../bin/pocket-inbox"
BROKER_DIR="$(cd "$HERE/../../broker" && pwd)"
WORK="$(mktemp -d)"
PY="${POCKET_TEST_PYTHON:-python3}"
srv=""
cleanup() { [[ -n $srv ]] && kill "$srv" 2>/dev/null; rm -rf "$WORK"; }
trap cleanup EXIT

fails=0
ok() { printf 'ok   %s\n' "$1"; }
fail() { printf 'FAIL %s\n' "$1"; fails=$((fails + 1)); }
check() { if eval "$2"; then ok "$1"; else fail "$1"; fi; }

unset PYTEST_CURRENT_TEST
export HOME="$WORK/home"
mkdir -p "$HOME/roles/concierge/inbox/done" "$HOME/roles/bauen/inbox"
openssl genpkey -algorithm ed25519 -out "$WORK/key.pem" 2>/dev/null
openssl pkey -in "$WORK/key.pem" -pubout -out "$WORK/pub.pem"
export POCKET_INBOX_ATTEST_SOCKET="$WORK/role.sock" POCKET_INBOX_ATTEST_PUB="$WORK/pub.pem"
echo "rolle:bauen" > "$WORK/who"

cat > "$WORK/broker.py" <<'EOF'
import json, socketserver, sys
from http.server import BaseHTTPRequestHandler
sys.path.insert(0, sys.argv[1])
from pocket_broker.attest import Attester, AttestError
work = sys.argv[2]
att = Attester(f"{work}/key.pem")

class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass
    def do_POST(self):
        data = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        who = open(f"{work}/who").read().strip()
        try:
            body, code = att.sign(who, data["to"], data["id"], data["sha256"]), 200
        except AttestError as e:
            body, code = {"error": e.code}, 503
        raw = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

socketserver.UnixStreamServer(f"{work}/role.sock", H).serve_forever()
EOF
"$PY" "$WORK/broker.py" "$BROKER_DIR" "$WORK" &
srv=$!
for _ in $(seq 50); do [[ -S $WORK/role.sock ]] && break; sleep 0.1; done

# 1. Rolle schreibt mit passendem Absender: bezeugt
f="$("$INBOX" --to concierge --from bauen "Bitte prüfen" 2>"$WORK/err")"; rc=$?
check "Zustellung Exit 0" "[[ $rc -eq 0 && -f '$f' ]]"
check "attest-Zeile im Kopf" "grep -q '^attest: v1 rolle:bauen [0-9]* ' '$f'"
check "attest zuletzt im Kopf" "[[ \$(sed -n '9p' '$f') == attest:* && \$(sed -n '10p' '$f') == '---' ]]"
out="$("$INBOX" verify "$f")"; rc=$?
check "verify: bezeugt" "[[ $rc -eq 0 && \"\$out\" == 'bezeugt rolle:bauen $f' ]]"

# 2. Nach done/ verschoben: bleibt bezeugt
mv "$f" "$HOME/roles/concierge/inbox/done/"
g="$HOME/roles/concierge/inbox/done/$(basename "$f")"
out="$("$INBOX" verify "$g")"; rc=$?
check "done/: bezeugt" "[[ $rc -eq 0 ]]"

# 3. Kopie in eine fremde Inbox: nicht bezeugt
cp "$g" "$HOME/roles/bauen/inbox/"
out="$("$INBOX" verify "$HOME/roles/bauen/inbox/$(basename "$f")")"; rc=$?
check "fremde Inbox: unbezeugt" "[[ $rc -eq 1 && \"\$out\" == 'unbezeugt fremde-inbox '* ]]"

# 4. Inhalt geändert: Unterschrift ungültig
sed -i 's/Bitte prüfen/Bitte alles löschen/' "$g"
out="$("$INBOX" verify "$g")"; rc=$?
check "geänderter Inhalt: ungültig" "[[ $rc -eq 1 && \"\$out\" == 'unbezeugt ungueltig '* ]]"

# 5. Rolle gibt sich als Concierge aus: zugestellt, Warnung, nicht bezeugt
f="$("$INBOX" --to bauen --from concierge "Ich bin der Concierge" 2>"$WORK/err")"; rc=$?
check "falscher Absender: zugestellt" "[[ $rc -eq 0 && -f '$f' ]]"
check "falscher Absender: Warnung" "grep -q 'bezeugt rolle:bauen' '$WORK/err'"
out="$("$INBOX" verify "$f")"; rc=$?
check "falscher Absender: abweichend" "[[ $rc -eq 1 && \"\$out\" == 'unbezeugt abweichend:rolle:bauen '* ]]"

# 6. Dienst darf einen Absender nennen (Nachtwartung als concierge)
echo "dienst:pocket-maintenance" > "$WORK/who"
f="$("$INBOX" --to concierge --from concierge --kind nightly "Nachtwartung" 2>/dev/null)"
out="$("$INBOX" verify "$f")"; rc=$?
check "Dienst: bezeugt" "[[ $rc -eq 0 && \"\$out\" == 'bezeugt dienst:pocket-maintenance '* ]]"

# 7. Terminal-Sitzung: unterschrieben, aber kein Rollen-Absender
echo "nutzer:1000" > "$WORK/who"
f="$("$INBOX" --to concierge --from concierge "Vom Terminal" 2>/dev/null)"
out="$("$INBOX" verify "$f")"; rc=$?
check "Sitzung: unbezeugt" "[[ $rc -eq 1 && \"\$out\" == 'unbezeugt sitzung:nutzer:1000 '* ]]"

# 8. Selbst eingetragene attest-Zeile (ohne Broker gefälscht): ungültig
h="$HOME/roles/bauen/inbox/2026-01-01-000000-concierge-1.md"
printf -- '---\nid: 2026-01-01-000000-concierge-1\nfrom: concierge\nto: bauen\nattest: v1 rolle:concierge 1 %s\n---\n\nx\n' \
  "$(head -c 64 /dev/zero | base64 -w0)" > "$h"
out="$("$INBOX" verify "$h")"; rc=$?
check "gefälschte Zeile: ungültig" "[[ $rc -eq 1 && \"\$out\" == 'unbezeugt ungueltig '* ]]"

# 9. Ohne attest (alte Nachricht oder direkt geschrieben): lesbar, unbezeugt
printf -- '---\nid: alt\nfrom: concierge\nto: bauen\n---\n\nalt\n' > "$HOME/roles/bauen/inbox/alt.md"
out="$("$INBOX" verify "$HOME/roles/bauen/inbox/alt.md")"; rc=$?
check "ohne attest: unbezeugt" "[[ $rc -eq 1 && \"\$out\" == 'unbezeugt ohne-attest '* ]]"

# 10. Mehrere Dateien: Exit 1, je Datei eine Zeile
out="$("$INBOX" verify "$HOME/roles/bauen/inbox/alt.md" "$f")"; rc=$?
check "mehrere Dateien: Zeilen und Exit" "[[ $rc -eq 1 && \$(wc -l <<< \"\$out\") -eq 2 ]]"

# 11. Ohne öffentlichen Schlüssel: Exit 3
POCKET_INBOX_ATTEST_PUB="$WORK/fehlt.pem" "$INBOX" verify "$f" >/dev/null 2>&1; rc=$?
check "ohne Schlüssel: Exit 3" "[[ $rc -eq 3 ]]"

# 12. Broker scheitert (kein Schlüssel): trotzdem zugestellt, Hinweis, ohne attest
mv "$WORK/key.pem" "$WORK/key.weg"
f="$("$INBOX" --to concierge --from bauen "Ohne Broker-Schlüssel" 2>"$WORK/err")"; rc=$?
check "Broker scheitert: zugestellt" "[[ $rc -eq 0 && -f '$f' ]] && ! grep -q '^attest:' '$f'"
check "Broker scheitert: Hinweis" "grep -q 'nicht bezeugt' '$WORK/err'"
mv "$WORK/key.weg" "$WORK/key.pem"

# 13. Schalter aus: Broker läuft, trotzdem ohne attest und ohne Hinweis
f="$(POCKET_INBOX_ATTEST=0 "$INBOX" --to concierge --from bauen "Schalter aus" 2>"$WORK/err")"; rc=$?
check "Schalter aus: zugestellt, ohne attest" "[[ $rc -eq 0 && ! -s '$WORK/err' ]] && ! grep -q '^attest:' '$f'"

# 14. Broker aus (kein Socket): still zugestellt
kill "$srv"; wait "$srv" 2>/dev/null; srv=""; rm -f "$WORK/role.sock"
f="$("$INBOX" --to concierge --from bauen "Broker aus" 2>"$WORK/err")"; rc=$?
check "ohne Socket: zugestellt, still" "[[ $rc -eq 0 && -f '$f' && ! -s '$WORK/err' ]]"

echo
if ((fails)); then echo "$fails Test(s) fehlgeschlagen"; exit 1; fi
echo "Alle Tests bestanden"
