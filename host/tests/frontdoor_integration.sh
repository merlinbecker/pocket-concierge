#!/usr/bin/env bash
# Integrationstest der Frontdoor (Spec 011): echtes nginx, pocket-server (PDC_AGENT=echo), Rechte-Broker
# (Spec 005, ohne OpenBao) und ein Test-Dienst, alles an 127.0.0.1 bzw. Unix-Sockets in einem Temp-Ordner.
# Braucht nginx (mit auth_request), curl und ein Python mit den Paketen aus server/requirements.txt und
# broker/requirements.txt.
#
#   FRONTDOOR_NGINX=/usr/sbin/nginx PYTHON=server/.venv/bin/python bash host/tests/frontdoor_integration.sh
#
# Nicht NGINX: diese Umgebungsvariable liest nginx selbst (geerbte Sockets).

set -uo pipefail
unset NGINX   # liest nginx selbst (geerbte Sockets)

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(dirname "$(dirname "$HERE")")"
NGX="${FRONTDOOR_NGINX:-$(command -v nginx || echo /usr/sbin/nginx)}"
PYTHON="$(command -v "${PYTHON:-python3}")" || { echo "Python fehlt" >&2; exit 1; }
[[ $PYTHON == /* ]] || PYTHON="$PWD/$PYTHON"
MIME="${MIME_TYPES:-/etc/nginx/mime.types}"
[[ -x $NGX ]] || { echo "nginx fehlt ($NGX)" >&2; exit 1; }
[[ -r $MIME ]] || MIME="$(dirname "$(dirname "$NGX")")/../etc/nginx/mime.types"

W="$(mktemp -d)"
pids=()
cleanup() { for p in "${pids[@]}"; do kill "$p" 2>/dev/null; done; wait 2>/dev/null; rm -rf "$W"; }
trap cleanup EXIT

fails=0
ok() { printf 'ok   %s\n' "$1"; }
fail() { printf 'FAIL %s\n' "$1"; fails=$((fails + 1)); }
expect() { if [[ $2 == "$3" ]]; then ok "$1"; else fail "$1 (erwartet $3, bekommen $2)"; fi; }
has() { if [[ $2 == *"$3"* ]]; then ok "$1"; else fail "$1 (fehlt: $3)"; fi; }
hasnt() { if [[ $2 != *"$3"* ]]; then ok "$1"; else fail "$1 (enthält: $3)"; fi; }

SP=18000 SPP=18001 FP=18080 FPP=18081 UP=18123
LOGIN=nutzer@example.org
GHSECRET=TEST-INTEGRATION-CLIENT-SECRET-0123
TS=(-H "Tailscale-User-Login: $LOGIN" -H "X-Forwarded-For: 100.64.0.5" -H "X-Forwarded-Proto: https")
PUB=(-H "X-Forwarded-For: 203.0.113.7" -H "X-Forwarded-Proto: https" -H "Tailscale-Funnel-Request: ?1")

# --- Testseite, Geheimnis außerhalb, Symlink nach draußen ---------------------------
mkdir -p "$W/home/projekt/dist/sub" "$W/home/projekt/dist/assets" "$W/sites" "$W/out" "$W/rt" "$W/data"
echo '<h1>Testseite</h1>' > "$W/home/projekt/dist/index.html"
echo 'datei-inhalt' > "$W/home/projekt/dist/sub/file.txt"
echo 'console.log(1)' > "$W/home/projekt/dist/assets/app.js"
echo 'GEHEIM-DOTFILE' > "$W/home/projekt/dist/.env"
echo 'GEHEIM-DRAUSSEN' > "$W/home/draussen.txt"
ln -s "$W/home/draussen.txt" "$W/home/projekt/dist/link.txt"
printf 'NAME=testseite\nTITLE=Testseite\nTYPE=static\nTARGET=%s\n' "$W/home/projekt/dist" > "$W/sites/testseite.conf"
mkdir -p "$W/home/projekt2/dist/assets" "$W/home/projekt2/dist/sub"
echo '<h1>Ohne SPA v1</h1>' > "$W/home/projekt2/dist/index.html"
echo 'asset-v1' > "$W/home/projekt2/dist/assets/x.js"
echo 'unterseite' > "$W/home/projekt2/dist/sub/index.html"
printf 'NAME=ohne\nTYPE=static\nTARGET=%s\nSPA=0\n' "$W/home/projekt2/dist" > "$W/sites/ohne.conf"
printf 'NAME=dienst\nTITLE=Dienst\nTYPE=upstream\nTARGET=http://127.0.0.1:%s\nZONE=tailnet-only\nSTRIP=1\n' "$UP" > "$W/sites/dienst.conf"
printf 'NAME=offen\nTYPE=upstream\nTARGET=http://127.0.0.1:%s\n' "$UP" > "$W/sites/offen.conf"
printf 'NAME=privat\nTITLE=Privat\nTYPE=upstream\nTARGET=http://127.0.0.1:%s\nZONE=owner-only\n' "$UP" > "$W/sites/privat.conf"

# --- Test-Dienst: gibt Pfad und Kopfzeilen als JSON zurück ------------------------
cat > "$W/echo.py" <<'EOF'
import json, sys
from http.server import BaseHTTPRequestHandler, HTTPServer
class H(BaseHTTPRequestHandler):
    def reply(self):
        n = int(self.headers.get("content-length") or 0)
        if n: self.rfile.read(n)
        body = json.dumps({"path": self.path, "method": self.command,
                           "headers": {k.lower(): v for k, v in self.headers.items()}}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)
    do_GET = do_POST = reply
    def log_message(self, *a): pass
HTTPServer(("127.0.0.1", int(sys.argv[1])), H).serve_forever()
EOF
"$PYTHON" -I "$W/echo.py" "$UP" & pids+=($!)

# --- pocket-server -------------------------------------------------------------------
# GitHub-Zugangsdaten wie vom Rechte-Broker (Platzhalter); öffentlich gilt nur GitHub (Nachtrag Spec 015)
mkdir -p "$W/cred"
printf 'PDC_GITHUB_CLIENT_ID=Ov23liINTEGRATION\nPDC_GITHUB_CLIENT_SECRET=%s\nPDC_GITHUB_ALLOWED_ID=4242\n' "$GHSECRET" \
  > "$W/cred/github-oauth"
chmod 600 "$W/cred/github-oauth"
# Kontenliste wie vom Broker (Spec 017): Eigentümer 4242, Gast 5151 nur für die Testseite
printf '{"version":1,"accounts":[{"id":4242,"owner":true,"sites":"*"},{"id":5151,"owner":false,"sites":["testseite"]}]}\n' \
  > "$W/cred/github-accounts"
chmod 600 "$W/cred/github-accounts"
mkdir -p "$W/ablage"   # Ablage für Dateien (Spec 058), Grenze 20 MB
(cd "$REPO/server" && exec env PDC_FILES_DIR="$W/ablage" PDC_FILES_MAX_MB=20 PDC_FILES_MIN_FREE_MB=0 \
  PDC_INBOX_CMD=true PDC_DATA="$W/data" PDC_TOKEN=geraet PDC_CARD_TOKEN=karte PDC_AGENT=echo PDC_STT=none \
  PDC_ALLOWED_LOGINS="$LOGIN" PDC_GITHUB_CREDENTIAL_FILE="$W/cred/github-oauth" \
  PDC_WEB_ORIGIN=https://knoten.example.invalid PDC_SITES_FILE="$W/out/sites.json" \
  PDC_PORT=$SP PDC_PUBLIC_PORT=$SPP "$PYTHON" serve.py >"$W/server.log" 2>&1) & pids+=($!)

# --- Rechte-Broker (Spec 005): Web-Socket hinter der Frontdoor, OpenBao fehlt absichtlich ---------
mkdir -p "$W/brun"
(cd "$REPO/broker" && exec env PKB_DATA="$W/bdata" PKB_RUN="$W/brun" PKB_VAULT_SOCKET="$W/kein-bao.sock" \
  PKB_ALLOWED_LOGINS="$LOGIN" "$PYTHON" -m pocket_broker.serve >"$W/broker.log" 2>&1) & pids+=($!)

# --- Frontdoor -----------------------------------------------------------------------
python3 -I "$REPO/host/lib/frontdoor.py" render --sites-dir "$W/sites" --root "$W/home" --out-dir "$W/out" \
  --port $FP --public-port $FPP --server-port $SP --server-public-port $SPP --runtime-dir "$W/rt" \
  --mime-types "$MIME" --access-log "$W/access.log" --broker-socket "$W/brun/web.sock" --files-max-mb 20
if "$NGX" -e stderr -t -q -c "$W/out/nginx.conf"; then ok "nginx -t"; else fail "nginx -t"; exit 1; fi
"$NGX" -e "$W/error.log" -c "$W/out/nginx.conf" -g 'daemon off;' & pids+=($!)

for _ in $(seq 50); do
  curl -s -o /dev/null "http://127.0.0.1:$SP/health" && curl -s -o /dev/null "http://127.0.0.1:$FP/login" && break
  sleep 0.2
done
curl -s -o /dev/null "http://127.0.0.1:$SP/health" || { echo "pocket-server startet nicht:"; cat "$W/server.log"; exit 1; }

code() { curl -s -o /dev/null -w '%{http_code}' "$@"; }
pub() { local p="$1"; shift; curl -s "${PUB[@]}" "$@" "http://127.0.0.1:$FPP$p"; }
tsn() { local p="$1"; shift; curl -s "${TS[@]}" "$@" "http://127.0.0.1:$FP$p"; }
cookie_of() { sed -n 's/^set-cookie: \(__Host-pdc-[a-z]*=[^;]*\).*/\1/Ip' | tr -d '\r' | head -1; }
# Öffentliche Sitzung wie nach einer GitHub-Anmeldung des Kontos 4242 (der OAuth-Ablauf steht in den pytest-Tests)
gh_session() {
  "$PYTHON" -I - "$W/data/pdc.db" "${1:-4242}" <<'PY'
import hashlib, secrets, sqlite3, sys, time
s, now = secrets.token_urlsafe(32), time.time()
db = sqlite3.connect(sys.argv[1])
db.execute("INSERT INTO web_sessions (id_hash, created, expires, last_used, entrance, pw_tag, origin) "
           "VALUES (?,?,?,?,?,?,?)", (hashlib.sha256(s.encode()).hexdigest(), now, now + 3600, now, "public",
                                      hashlib.sha256(f"github:{sys.argv[2]}".encode()).hexdigest()[:16], "github"))
db.commit()
print("__Host-pdc-pub=" + s)
PY
}

# --- ohne Sitzung ----------------------------------------------------------------------
loc="$(pub /testseite/ -o /dev/null -w '%{http_code} %{redirect_url}' -H 'Accept: text/html,*/*')"
has "öffentlich ohne Sitzung: Navigation → Anmeldung" "$loc" "302 http://127.0.0.1:$FPP/login?next=%2Ftestseite%2F"
# Spec 060: Rückruf eines fremden Anmeldedienstes (seitenfremd, Strict-Cookie fehlt) → Zwischenseite gleicher Herkunft
rr='/broker/oauth/rueckruf?code=abc&state=xyz'
relay="$(pub "$rr" -H 'Accept: text/html' -H 'Sec-Fetch-Site: cross-site' -H 'Sec-Fetch-Mode: navigate' -w '\n%{http_code}')"
has "öffentlich: seitenfremder Rückruf → Zwischenseite" "$relay" 'content="0;url=/broker/oauth/rueckruf?code=abc&amp;state=xyz"'
has "öffentlich: seitenfremder Rückruf → 200" "$relay" $'\n200'
loc="$(pub "$rr" -o /dev/null -w '%{http_code} %{redirect_url}' -H 'Accept: text/html' -H 'Sec-Fetch-Site: same-origin')"
has "öffentlich: Rückruf gleicher Herkunft ohne Sitzung → Anmeldung mit Query" "$loc" \
  "302 http://127.0.0.1:$FPP/login?next=%2Fbroker%2Foauth%2Frueckruf%3Fcode%3Dabc%26state%3Dxyz"
loc="$(pub /testseite/ -o /dev/null -w '%{http_code} %{redirect_url}' -H 'Accept: text/html' -H 'Sec-Fetch-Site: cross-site')"
has "öffentlich: seitenfremd auf andere Seite → Anmeldung" "$loc" "302 http://127.0.0.1:$FPP/login?next=%2Ftestseite%2F"
expect "öffentlich ohne Sitzung: POST → 401" "$(pub /concierge/api/inbox -o /dev/null -w '%{http_code}' -X POST -H 'Accept: text/html' --data x)" 401
expect "öffentlich ohne Sitzung: Abruf → 401" "$(pub /testseite/ -o /dev/null -w '%{http_code}')" 401
expect "öffentlich ohne Sitzung: /concierge/api → 401" "$(pub /concierge/api/inbox -o /dev/null -w '%{http_code}')" 401
expect "/login offen" "$(pub /login -o /dev/null -w '%{http_code}')" 200
expect "/ ohne Sitzung → Anmeldung" "$(pub / -o /dev/null -w '%{http_code}')" 302

# Grundsatz (Spec 018, arc42 Kap. 2 und 8): keine Seite ist je ohne Anmeldung erreichbar, auch keine Assets.
# Von außen ohne Sitzung: 401 bzw. Weiterleitung zur Anmeldung, oder 404 (gibt es von außen nicht).
no_login_paths=(/ /concierge/ /concierge/app.js /concierge/style.css /concierge/gfx/fonts/x.fnt /concierge/api/inbox
  /broker/ /broker/static/app.js /broker/api/state /auth/home.js /auth/session)
while IFS= read -r n; do
  no_login_paths+=("/$n/" "/$n/index.html" "/$n/assets/app.js" "/$n/sub/file.txt" "/$n/x")
done < <(sed -n 's/.*"name": "\([a-z0-9-]*\)".*/\1/p' "$W/out/sites.json")
check_no_login() {   # $1 = Beschreibung, $2 = Basis-URL des Eingangs, dann weitere curl-Argumente
  local label="$1" base="$2" p c c2; shift 2
  for p in "${no_login_paths[@]}"; do
    c="$(curl -s -o /dev/null -w '%{http_code}' "$@" "$base$p")"
    c2="$(curl -s -o /dev/null -w '%{http_code}' -H 'Accept: text/html' "$@" "$base$p")"
    if [[ $c =~ ^(302|401|404)$ && $c2 =~ ^(302|401|404)$ ]]; then ok "$label ohne Sitzung $p ($c/$c2)"
    else fail "$label ohne Sitzung $p erreichbar ($c/$c2)"; fi
  done
}

check_no_login "öffentlich" "http://127.0.0.1:$FPP" "${PUB[@]}"

# --- öffentlich: nie intern ----------------------------------------------------------------
for p in /internal/cards /health /auth/check /inbox /task-text /events /rec/x /assets/x.png /dienst/ /.env; do
  expect "öffentlich $p → 404" "$(pub "$p" -o /dev/null -w '%{http_code}' -H "X-Token: geraet" -H "Tailscale-User-Login: $LOGIN" -H "X-PDC-Zone: tailnet")" 404
done
expect "Tailnet /internal/cards → 404" "$(tsn /internal/cards -o /dev/null -w '%{http_code}' -X POST)" 404
expect "Tailnet /health → 404" "$(tsn /health -o /dev/null -w '%{http_code}')" 404

# --- Login öffentlich -------------------------------------------------------------------------
expect "öffentlich: Passwort-Anmeldung entfällt (410)" "$(pub /auth/login -o /dev/null -w '%{http_code}' -X POST -H 'X-PDC-CSRF: login' -H 'Content-Type: application/json' --data '{"password":"x"}')" 410
has "öffentlich: Anmeldeseite nur mit GitHub" "$(pub /auth/methods)" '"github":true,"password":false'
PC="$(gh_session)"
has "öffentlich: Sitzung (GitHub)" "$PC" "__Host-pdc-pub="

expect "öffentlich: Testseite mit Sitzung" "$(pub /testseite/ -o /dev/null -w '%{http_code}' -H "Cookie: $PC")" 200
has "Testseite liefert index.html" "$(pub /testseite/ -H "Cookie: $PC")" "Testseite"
has "Unterordner" "$(pub /testseite/sub/file.txt -H "Cookie: $PC")" "datei-inhalt"
has "SPA-Rückfall" "$(pub /testseite/irgendwo/route -H "Cookie: $PC")" "Testseite"
expect "ohne Schrägstrich → 301" "$(pub /testseite -o /dev/null -w '%{http_code}' -H "Cookie: $PC")" 301
hdrs="$(pub /testseite/ -D - -o /dev/null -H "Cookie: $PC")"
has "HSTS öffentlich" "$hdrs" "Strict-Transport-Security"
has "nosniff" "$hdrs" "X-Content-Type-Options: nosniff"
has "frame-ancestors" "$hdrs" "frame-ancestors 'none'"
has "index.html nicht speichern" "$hdrs" "Cache-Control: no-store"
has "kein gemeinsamer Zwischenspeicher" "$(pub /testseite/sub/file.txt -D - -o /dev/null -H "Cookie: $PC")" "Cache-Control: private, no-cache"
for p in /testseite/.env /testseite/link.txt "/testseite/%2e%2e/draussen.txt" "/testseite/../draussen.txt" \
         "/testseite/..%2fdraussen.txt" "/testseite/sub/%2e%2e/%2e%2e/draussen.txt"; do
  body="$(pub "$p" --path-as-is -H "Cookie: $PC")"
  hasnt "kein Ausbruch: $p" "$body" "GEHEIM"
done
# Seite ohne SPA-Rückfall, gebaut mit base "/ohne/" (Pfad ohne Präfix-Entfernen auf das Verzeichnis)
expect "ohne SPA: Asset ohne Sitzung 401" "$(pub /ohne/assets/x.js -o /dev/null -w '%{http_code}')" 401
expect "ohne SPA: /ohne → 301" "$(pub /ohne -o /dev/null -w '%{http_code}' -H "Cookie: $PC")" 301
has "ohne SPA: index.html für /ohne/" "$(pub /ohne/ -H "Cookie: $PC")" "Ohne SPA v1"
has "ohne SPA: Asset" "$(pub /ohne/assets/x.js -H "Cookie: $PC")" "asset-v1"
expect "ohne SPA: unbekannter Pfad 404" "$(pub /ohne/route -o /dev/null -w '%{http_code}' -H "Cookie: $PC")" 404
has "ohne SPA: Unterordner liefert index.html" "$(pub /ohne/sub/ -H "Cookie: $PC")" "unterseite"
expect "ohne SPA: Ordner ohne index.html 404, kein Listing" "$(pub /ohne/assets/ -o /dev/null -w '%{http_code}' -H "Cookie: $PC")" 404
has "Cache: index no-store" "$(pub /ohne/ -D - -o /dev/null -H "Cookie: $PC")" "Cache-Control: no-store"
has "Cache: Asset privat" "$(pub /ohne/assets/x.js -D - -o /dev/null -H "Cookie: $PC")" "Cache-Control: private, no-cache"
has "Cache: 404 privat" "$(pub /ohne/route -D - -o /dev/null -H "Cookie: $PC")" "Cache-Control: private, no-cache"
has "Cache: Anmeldung nicht speichern" "$(pub /ohne/assets/x.js -D - -o /dev/null)" "Cache-Control: no-store"
# Neu-Build: dist/ wird ersetzt, die Frontdoor liefert ohne Reload den neuen Stand
rm -rf "$W/home/projekt2/dist" && mkdir -p "$W/home/projekt2/dist/assets"
echo '<h1>Ohne SPA v2</h1>' > "$W/home/projekt2/dist/index.html"
echo 'asset-v2' > "$W/home/projekt2/dist/assets/y.js"
has "Neu-Build: neue index.html" "$(pub /ohne/ -H "Cookie: $PC")" "Ohne SPA v2"
has "Neu-Build: neues Asset" "$(pub /ohne/assets/y.js -H "Cookie: $PC")" "asset-v2"
expect "Neu-Build: altes Asset weg" "$(pub /ohne/assets/x.js -o /dev/null -w '%{http_code}' -H "Cookie: $PC")" 404
expect "statisch nur lesend (POST → 403)" "$(pub /testseite/ -o /dev/null -w '%{http_code}' -X POST -H "Cookie: $PC")" 403
expect "tailnet-only öffentlich auch mit Sitzung 404" "$(pub /dienst/ -o /dev/null -w '%{http_code}' -H "Cookie: $PC")" 404
has "Startseite listet öffentliche Seite" "$(pub / -H "Cookie: $PC")" 'href="/testseite/"'
home_pub="$(pub / -H "Cookie: $PC")"
hasnt "Startseite öffentlich: tailnet-only ohne Link" "$home_pub" 'href="/dienst/"'
has "Startseite öffentlich: tailnet-only grau (Spec 018)" "$home_pub" 'nur im Tailnet'
has "Startseite öffentlich: Etikett von außen" "$home_pub" 'auch von außen (GitHub-Login)'
has "Startseite öffentlich: Broker für den Eigentümer" "$home_pub" 'href="/broker/"'
has "Startseite öffentlich: owner-only für den Eigentümer" "$home_pub" 'href="/privat/"'
expect "owner-only: Eigentümer" "$(pub /privat/x -o /dev/null -w '%{http_code}' -H "Cookie: $PC")" 200
has "Web-UI unter /concierge/" "$(pub /concierge/ -H "Cookie: $PC")" 'id="screen"'
has "SSE über die Frontdoor" "$(pub '/concierge/api/events?once=1' -D - -H "Cookie: $PC")" "text/event-stream"
echo_pub="$(pub /offen/x -H "Cookie: $PC; fremd=1" -H "Tailscale-User-Login: $LOGIN")"
has "öffentlicher Dienst: Pfad unverändert" "$echo_pub" '"path": "/offen/x"'
hasnt "öffentlicher Dienst: kein Sitzungs-Cookie" "$echo_pub" "__Host-pdc"
has "öffentlicher Dienst: eigene Cookies bleiben" "$echo_pub" "fremd=1"
hasnt "öffentlicher Dienst: keine Tailscale-Identität" "$echo_pub" "tailscale-user-login"
has "öffentlicher Dienst: Zone public" "$echo_pub" '"x-pdc-zone": "public"'

# --- Seitenrechte je Konto (Spec 017): Gast nur Testseite; Seite aus $pdc_site (X-PDC-Site) und Pfad -------------
GUEST="$(gh_session 5151)"
expect "Gast: erlaubte Seite" "$(pub /testseite/ -o /dev/null -w '%{http_code}' -H "Cookie: $GUEST")" 200
expect "Gast: andere Seite → 403" "$(pub /ohne/ -o /dev/null -w '%{http_code}' -H "Cookie: $GUEST")" 403
expect "Gast: kodierter Pfad zur anderen Seite → 403" "$(pub /%6fhne/ --path-as-is -o /dev/null -w '%{http_code}' -H "Cookie: $GUEST")" 403
expect "Gast: Dienst → 403" "$(pub /offen/x -o /dev/null -w '%{http_code}' -H "Cookie: $GUEST")" 403
expect "Gast: Web-UI → 403" "$(pub /concierge/api/inbox -o /dev/null -w '%{http_code}' -H "Cookie: $GUEST")" 403
expect "Gast: owner-only → 403" "$(pub /privat/x -o /dev/null -w '%{http_code}' -H "Cookie: $GUEST")" 403
expect "Gast: Broker → 403" "$(pub /broker/api/state -o /dev/null -w '%{http_code}' -H "Cookie: $GUEST")" 403
expect "Gast: Broker mit gefälschter Seitenzone → 403" "$(pub /broker/api/state -o /dev/null -w '%{http_code}' -H "Cookie: $GUEST" -H 'X-PDC-Site-Zone: public' -H 'X-PDC-Site: testseite')" 403
page="$(pub / -H "Cookie: $GUEST")"
has "Gast: Startseite mit erlaubter Seite" "$page" 'href="/testseite/"'
hasnt "Gast: Startseite ohne Web-UI" "$page" 'href="/concierge/"'
hasnt "Gast: Startseite ohne Broker" "$page" '/broker/'
hasnt "Gast: Startseite ohne owner-only" "$page" 'Privat'
expect "Eigentümer: andere Seite" "$(pub /ohne/ -o /dev/null -w '%{http_code}' -H "Cookie: $PC")" 200
expect "unbekanntes Konto: keine Sitzung" "$(pub /testseite/ -o /dev/null -w '%{http_code}' -H "Cookie: $(gh_session 6161)")" 401

# --- Tailnet ------------------------------------------------------------------------------------
# Tailnet: die Tailscale-Identität aus der Allowlist reicht, keine Web-Sitzung (Nachtrag Spec 015)
TC="unbenutzt=1"
expect "Tailnet: ohne Sitzung Testseite" "$(tsn /testseite/ -o /dev/null -w '%{http_code}')" 200
expect "Tailnet: ohne Sitzung Web-UI-API" "$(tsn /concierge/api/inbox -o /dev/null -w '%{http_code}')" 200
expect "Tailnet: Passwort-Anmeldung entfällt (410)" "$(tsn /auth/login -o /dev/null -w '%{http_code}' -X POST -H 'X-PDC-CSRF: login' -H 'Content-Type: application/json' --data '{"password":"x"}')" 410
expect "Tailnet ohne Identität (nur Kopfzeilen der Weiterleitung) → 403" "$(curl -s -o /dev/null -w '%{http_code}' -H "X-Forwarded-For: 100.64.0.5" "http://127.0.0.1:$FP/testseite/")" 403
expect "Tailnet: Testseite" "$(tsn /testseite/ -o /dev/null -w '%{http_code}' -H "Cookie: $TC")" 200
hasnt "Tailnet: kein HSTS" "$(tsn /testseite/ -D - -o /dev/null -H "Cookie: $TC")" "Strict-Transport-Security"
echo_ts="$(tsn /dienst/x?a=1 -H "Cookie: andere=2; $TC" -H 'Connection: Upgrade' -H 'Upgrade: websocket')"
has "Dienst: Präfix entfernt" "$echo_ts" '"path": "/x?a=1"'
hasnt "Dienst: kein Sitzungs-Cookie" "$echo_ts" "__Host-pdc"
has "Dienst: eigene Cookies bleiben" "$echo_ts" "andere=2"
has "Dienst: WebSocket-Upgrade weitergereicht" "$echo_ts" '"upgrade": "websocket"'
has "Dienst: Zone tailnet" "$echo_ts" '"x-pdc-zone": "tailnet"'
has "Startseite im Tailnet mit tailnet-only" "$(tsn / -H "Cookie: $TC")" 'href="/dienst/"'
expect "Dienst: POST gleiche Herkunft" "$(tsn /dienst/x -o /dev/null -w '%{http_code}' -X POST -H "Cookie: $TC" -H "Origin: http://127.0.0.1:$FP")" 200
expect "Dienst: POST fremde Herkunft → 403" "$(tsn /dienst/x -o /dev/null -w '%{http_code}' -X POST -H "Cookie: $TC" -H 'Origin: https://evil.example')" 403
expect "Tailnet: fremder Login → 403" "$(curl -s -o /dev/null -w '%{http_code}' -H 'Tailscale-User-Login: fremd@example.org' -H "Cookie: $TC" "http://127.0.0.1:$FP/testseite/")" 403
expect "Tailnet: Geräte-API mit Token" "$(tsn /inbox -o /dev/null -w '%{http_code}' -H 'X-Token: geraet')" 200
expect "alter Pfad /index.html → 308" "$(tsn /index.html -o /dev/null -w '%{http_code}')" 308

# --- Rechte-Broker über die Frontdoor ---------------------------------------------------------------
for _ in $(seq 50); do [[ -S $W/brun/web.sock ]] && break; sleep 0.2; done
UNSEAL='UNSEAL-INTEGRATION-TESTSCHLUESSEL-0123456789'
# Spec 018/034: von außen nur für den Eigentümer, der darf ohne Step-up auch ändern
has "Broker öffentlich Eigentümer: Seite" "$(pub /broker/ -H "Cookie: $PC")" "Rechte-Broker"
resp="$(pub /broker/api/state -i -H "Cookie: $PC" -H "Tailscale-User-Login: $LOGIN" -H 'X-PDC-Zone: tailnet' -H 'X-PDC-Actor: github:angreifer')"
has "Broker öffentlich: Zone public trotz gefälschter Kopfzeilen" "$resp" '"zone":"public"'
has "Broker öffentlich: Akteur Eigentümer, nicht aus Kopfzeilen" "$resp" '"actor":"github:eigentuemer"'
PBC="$(printf '%s\n' "$resp" | sed -n 's/^set-cookie: \(__Host-pkb=[^;]*\).*/\1/Ip' | tr -d '\r' | head -1)"
pcsrf="$(printf '%s\n' "$resp" | sed -n 's/.*"csrf":"\([^"]*\)".*/\1/p')"
expect "Broker öffentlich: Ändern ohne CSRF-Token → 403" "$(pub /broker/api/lock -o /dev/null -w '%{http_code}' -X POST -H "Cookie: $PC; $PBC" -H "Origin: http://127.0.0.1:$FPP" -H 'Content-Type: application/json' --data '{}')" 403
expect "Broker öffentlich: Ändern fremde Herkunft → 403" "$(pub /broker/api/lock -o /dev/null -w '%{http_code}' -X POST -H "Cookie: $PC; $PBC" -H "X-PKB-CSRF: $pcsrf" -H 'Origin: https://evil.example' --data '{}')" 403
expect "Gast: Broker ändern → 403 an der Frontdoor" "$(pub /broker/api/lock -o /dev/null -w '%{http_code}' -X POST -H "Cookie: $GUEST; $PBC" -H "X-PKB-CSRF: $pcsrf" -H "Origin: http://127.0.0.1:$FPP" -H 'Content-Type: application/json' --data '{}')" 403
expect "Broker öffentlich: Ändern ohne Step-up" "$(pub /broker/api/lock -o /dev/null -w '%{http_code}' -X POST -H "Cookie: $PC; $PBC" -H "X-PKB-CSRF: $pcsrf" -H "Origin: http://127.0.0.1:$FPP" -H 'Content-Type: application/json' -H "Tailscale-User-Login: $LOGIN" -H 'X-PDC-Actor: github:angreifer' --data '{}')" 200
expect "Broker öffentlich: Sperre wieder aufheben" "$(pub /broker/api/unlock -o /dev/null -w '%{http_code}' -X POST -H "Cookie: $PC; $PBC" -H "X-PKB-CSRF: $pcsrf" -H "Origin: http://127.0.0.1:$FPP" -H 'Content-Type: application/json' --data '{}')" 200
paudit="$(tsn /broker/api/audit -H "Cookie: $TC")"
has "Protokoll des Brokers: Akteur von außen" "$paudit" '"actor":"github:eigentuemer"'
hasnt "Protokoll des Brokers: kein gefälschter Akteur" "$paudit" 'angreifer'
# Spec 034: /auth/github/callback gehört allein pocket-server, auch mit dem früheren state-Präfix brk.
expect "Rückruf mit state=brk.… geht an pocket-server (Login)" "$(pub '/auth/github/callback?code=x&state=brk.y' -o /dev/null -w '%{http_code}::%{redirect_url}')" "302::http://127.0.0.1:$FPP/login?fehler=abgelaufen"
expect "Rückruf ohne brk. geht an pocket-server (Login)" "$(pub '/auth/github/callback?code=x&state=y' -o /dev/null -w '%{http_code}::%{redirect_url}')" "302::http://127.0.0.1:$FPP/login?fehler=abgelaufen"
expect "frühere Broker-Weiche gibt es nicht mehr" "$(pub '/_pdc_broker_stepup?code=x&state=brk.y' -o /dev/null -w '%{http_code}')" 404
expect "alter Unterpfad öffentlich 404" "$(pub '/auth/github/callback/broker?code=x&state=brk.y' -o /dev/null -w '%{http_code}')" 404
expect "Broker Tailnet ohne Web-Sitzung: Ansehen erlaubt" "$(tsn /broker/api/state -o /dev/null -w '%{http_code}')" 200
expect "Broker fremder Login → 403" "$(curl -s -o /dev/null -w '%{http_code}' -H 'Tailscale-User-Login: fremd@example.org' -H "Cookie: $TC" "http://127.0.0.1:$FP/broker/")" 403
resp="$(tsn /broker/api/state -i -H "Cookie: $TC")"
has "Broker: Zustand über die Frontdoor" "$resp" '"vault":"unavailable"'
BC="$(printf '%s\n' "$resp" | sed -n 's/^set-cookie: \(__Host-pkb=[^;]*\).*/\1/Ip' | tr -d '\r' | head -1)"
has "Broker: eigenes Sitzungs-Cookie" "$BC" "__Host-pkb="
bcsrf="$(printf '%s\n' "$resp" | sed -n 's/.*"csrf":"\([^"]*\)".*/\1/p')"
has "Broker: Seite" "$(tsn /broker/ -H "Cookie: $TC; $BC")" "Rechte-Broker"
expect "Broker: POST ohne CSRF → 403" "$(tsn /broker/api/lock -o /dev/null -w '%{http_code}' -X POST -H "Cookie: $TC; $BC" -H "Origin: http://127.0.0.1:$FP" -H 'Content-Type: application/json' --data '{}')" 403
expect "Broker: POST fremde Herkunft → 403" "$(tsn /broker/api/lock -o /dev/null -w '%{http_code}' -X POST -H "Cookie: $TC; $BC" -H "X-PKB-CSRF: $bcsrf" -H 'Origin: https://evil.example' --data '{}')" 403
expect "Broker: Entsperren im Tailnet ohne Step-up (Tresor fehlt hier → 503)" "$(tsn /broker/api/unseal -o /dev/null -w '%{http_code}' -X POST -H "Cookie: $TC; $BC" -H "X-PKB-CSRF: $bcsrf" -H "Origin: http://127.0.0.1:$FP" -H 'Content-Type: application/json' --data "{\"key\":\"$UNSEAL\"}")" 503
expect "Broker: Step-up-Endpunkte gibt es nicht mehr" "$(tsn /broker/api/stepup/simple -o /dev/null -w '%{http_code}' -X POST -H "Cookie: $BC" -H "X-PKB-CSRF: $bcsrf" -H "Origin: http://127.0.0.1:$FP" -H 'Content-Type: application/json' --data '{}')" 404
has "Broker: Akteur im Tailnet" "$(tsn /broker/api/state -H "Cookie: $BC")" "\"actor\":\"tailnet:$LOGIN\""
expect "Broker: Alles sperren ohne Bestätigung" "$(tsn /broker/api/lock -o /dev/null -w '%{http_code}' -X POST -H "Cookie: $TC; $BC" -H "X-PKB-CSRF: $bcsrf" -H "Origin: http://127.0.0.1:$FP" -H 'Content-Type: application/json' --data '{}')" 200
has "Startseite im Tailnet mit Broker" "$(tsn / -H "Cookie: $TC")" 'href="/broker/"'

# --- Ablage für Dateien (Spec 058): Upload gestreamt durch nginx, Grenze an der Frontdoor -------------
head -c $((15 * 1024 * 1024)) /dev/urandom > "$W/gross.bin"   # über der allgemeinen Grenze von 10m
head -c $((21 * 1024 * 1024)) /dev/urandom > "$W/zugross.bin"
tcsrf="$(tsn /auth/session | sed -n 's/.*"csrf":"\([^"]*\)".*/\1/p')"
up() { tsn "/concierge/dateien/api/hochladen?name=$1" -o /dev/null -w '%{http_code}' -X PUT -H "X-PDC-CSRF: $tcsrf" \
  -H "Origin: http://127.0.0.1:$FP" -H 'Content-Type: application/octet-stream' --data-binary "@$2"; }
expect "Dateien: 15 MB durch die Frontdoor" "$(up gross.bin "$W/gross.bin")" 200
expect "Dateien: Inhalt unverändert" "$(cmp -s "$W/gross.bin" "$W/ablage/gross.bin" && echo gleich)" gleich
expect "Dateien: über der Grenze → 413 an der Frontdoor" "$(up zugross.bin "$W/zugross.bin")" 413
expect "Dateien: nach 413 nichts Halbes" "$(find "$W/ablage" -name '*.part' | wc -l)" 0
expect "Dateien: ohne CSRF → 403" "$(tsn '/concierge/dateien/api/hochladen?name=x' -o /dev/null -w '%{http_code}' -X PUT --data-binary x)" 403
expect "Dateien: öffentlich ohne Sitzung → 401" "$(pub '/concierge/dateien/api/hochladen?name=x' -o /dev/null -w '%{http_code}' -X PUT --data-binary x)" 401
expect "Dateien: andere Methode an der Upload-Location → 403" "$(tsn '/concierge/dateien/api/hochladen?name=x' -o /dev/null -w '%{http_code}' -X POST --data-binary x)" 403
expect "Dateien: Herunterladen mit Range" "$(tsn '/concierge/dateien/api/datei?pfad=gross.bin' -o /dev/null -w '%{http_code} %{size_download}' -H 'Range: bytes=0-99')" "206 100"
rm -f "$W/gross.bin" "$W/zugross.bin"

# --- Abmelden gilt für alle Seiten -------------------------------------------------------------
csrf="$(pub /auth/session -H "Cookie: $PC" | sed -n 's/.*"csrf":"\([^"]*\)".*/\1/p')"
expect "Abmelden" "$(pub /auth/logout -o /dev/null -w '%{http_code}' -X POST -H "Cookie: $PC" -H "X-PDC-CSRF: $csrf")" 200
expect "nach Abmelden: Testseite 401" "$(pub /testseite/ -o /dev/null -w '%{http_code}' -H "Cookie: $PC")" 401
expect "nach Abmelden: Dienst 401" "$(pub /offen/ -o /dev/null -w '%{http_code}' -H "Cookie: $PC")" 401
expect "nach Abmelden: Web-UI 401" "$(pub /concierge/api/inbox -o /dev/null -w '%{http_code}' -H "Cookie: $PC")" 401

# --- Gemeinsamer Eingang (Spec 015, Teil B): ein Port, Zone aus Kopfzeilen, gefälschte Kopfzeilen -------------
FE=18090
RT2="$(mktemp -d)"   # kurzer Pfad für die Unix-Sockets der Zonen-Blöcke
python3 -I "$REPO/host/lib/frontdoor.py" render --sites-dir "$W/sites" --root "$W/home" --out-dir "$W/out2" \
  --port $FE --server-port $SP --server-public-port $SPP --runtime-dir "$RT2" --entrance shared \
  --mime-types "$MIME" --access-log "$W/access2.log" --broker-socket "$W/brun/web.sock"
if "$NGX" -e stderr -t -q -c "$W/out2/nginx.conf"; then ok "gemeinsam: nginx -t"; else fail "gemeinsam: nginx -t"; fi
"$NGX" -e "$W/error2.log" -c "$W/out2/nginx.conf" -g 'daemon off;' & pids+=($!)
for _ in $(seq 50); do curl -s -o /dev/null "http://127.0.0.1:$FE/login" && break; sleep 0.2; done
expect "gemeinsam: kein Port $FPP-Ersatz" "$(grep -c "listen 127.0.0.1" "$W/out2/nginx.conf")" 1
gx() { local p="$1"; shift; curl -s "$@" "http://127.0.0.1:$FE$p"; }
FUN=(-H "Tailscale-Funnel-Request: ?1" -H "X-Forwarded-For: 203.0.113.9" -H "X-Forwarded-Proto: https")
check_no_login "gemeinsam Funnel" "http://127.0.0.1:$FE" "${FUN[@]}" -H "Tailscale-User-Login: $LOGIN" -H "Cookie: $TC"
check_no_login "gemeinsam ohne Kopfzeilen" "http://127.0.0.1:$FE"
for p in /inbox /task-text /events /rec/x /internal/cards /health /auth/check /dienst/ "/auth/emergency?t=x"; do
  expect "gemeinsam Funnel+Login $p → 404" "$(gx "$p" -o /dev/null -w '%{http_code}' "${FUN[@]}" -H "Tailscale-User-Login: $LOGIN" -H 'X-Token: geraet' -H "Cookie: $TC")" 404
  expect "gemeinsam ohne Kopfzeilen $p → 404" "$(gx "$p" -o /dev/null -w '%{http_code}' -H 'X-Token: geraet' -H "Cookie: $TC")" 404
done
expect "gemeinsam: _-Schreibweise gilt nicht als Tailnet" "$(gx /inbox -o /dev/null -w '%{http_code}' -H "Tailscale_User_Login: $LOGIN" -H 'X-Token: geraet')" 404
expect "gemeinsam: X-PDC-Zone gefälscht bleibt öffentlich" "$(gx /inbox -o /dev/null -w '%{http_code}' "${FUN[@]}" -H 'X-PDC-Zone: tailnet' -H "Tailscale-User-Login: $LOGIN" -H 'X-Token: geraet')" 404
expect "gemeinsam: Tailnet-Sitzung gilt öffentlich nicht" "$(gx /concierge/api/inbox -o /dev/null -w '%{http_code}' "${FUN[@]}" -H "Tailscale-User-Login: $LOGIN" -H "Cookie: $TC")" 401
expect "gemeinsam Tailnet: Geräte-API" "$(gx /inbox -o /dev/null -w '%{http_code}' "${TS[@]}" -H 'X-Token: geraet')" 200
expect "gemeinsam Tailnet: tailnet-only-Seite" "$(gx /dienst/ -o /dev/null -w '%{http_code}' "${TS[@]}" -H "Cookie: $TC")" 200
has "gemeinsam Tailnet: Broker" "$(gx /broker/ "${TS[@]}" -H "Cookie: $TC")" "Rechte-Broker"
has "gemeinsam Tailnet: Broker ohne Step-up" "$(gx /broker/api/state "${TS[@]}")" "\"actor\":\"tailnet:$LOGIN\""
hasnt "gemeinsam Tailnet: kein HSTS" "$(gx /testseite/ -D - -o /dev/null "${TS[@]}" -H "Cookie: $TC")" "Strict-Transport-Security"
echo_g="$(gx /dienst/x "${TS[@]}" -H "Cookie: $TC")"
has "gemeinsam Tailnet: Identität beim Dienst" "$echo_g" "\"tailscale-user-login\": \"$LOGIN\""
has "gemeinsam Tailnet: Zone tailnet" "$echo_g" '"x-pdc-zone": "tailnet"'
expect "gemeinsam öffentlich: Passwort-Anmeldung entfällt" "$(gx /auth/login -o /dev/null -w '%{http_code}' "${FUN[@]}" -X POST -H 'X-PDC-CSRF: login' -H 'Content-Type: application/json' --data '{"password":"x"}')" 410
GC="$(gh_session)"
expect "gemeinsam öffentlich: Testseite" "$(gx /testseite/ -o /dev/null -w '%{http_code}' "${FUN[@]}" -H "Cookie: $GC")" 200
has "gemeinsam öffentlich: HSTS" "$(gx /testseite/ -D - -o /dev/null "${FUN[@]}" -H "Cookie: $GC")" "Strict-Transport-Security"
echo_p="$(gx /offen/x "${FUN[@]}" -H "Tailscale-User-Login: $LOGIN" -H "Cookie: $GC")"
hasnt "gemeinsam öffentlich: keine Tailscale-Identität beim Dienst" "$echo_p" "tailscale-user-login"
has "gemeinsam öffentlich: Zone public" "$echo_p" '"x-pdc-zone": "public"'
expect "gemeinsam Tailnet: ohne Sitzung über die Identität" "$(gx /concierge/api/inbox -o /dev/null -w '%{http_code}' "${TS[@]}")" 200
hasnt "gemeinsam öffentlich: Startseite ohne tailnet-only-Link" "$(gx / "${FUN[@]}" -H "Cookie: $GC")" 'href="/dienst/"'
has "gemeinsam öffentlich: Broker für den Eigentümer" "$(gx /broker/api/state "${FUN[@]}" -H "Tailscale-User-Login: $LOGIN" -H "Cookie: $GC")" '"zone":"public"'
expect "gemeinsam öffentlich: Broker für den Gast → 403" "$(gx /broker/api/state -o /dev/null -w '%{http_code}' "${FUN[@]}" -H "Cookie: $(gh_session 5151)")" 403
# Notzugang: Einmal-Link nur lokal (SSH-Tunnel direkt auf pocket-server), nie über die Frontdoor
ET="$("$PYTHON" -I "$REPO/server/webauth.py" emergency --db "$W/data/pdc.db")"
expect "Notzugang öffentlich → 404" "$(gx "/auth/emergency?t=$ET" -o /dev/null -w '%{http_code}' "${FUN[@]}")" 404
expect "Notzugang im Tailnet → 404" "$(gx "/auth/emergency?t=$ET" -o /dev/null -w '%{http_code}' "${TS[@]}")" 404
resp="$(curl -s -i "http://127.0.0.1:$SP/auth/emergency?t=$ET")"
has "Notzugang lokal → 302" "$resp" "HTTP/1.1 302"
has "Notzugang: lokale Sitzung" "$(printf '%s\n' "$resp" | cookie_of)" "__Host-pdc-local="
expect "Notzugang: nur einmal" "$(curl -s -o /dev/null -w '%{http_code}' "http://127.0.0.1:$SP/auth/emergency?t=$ET")" 403
hasnt "Notzugang: Einmalwert nicht im Protokoll" "$(cat "$W/access2.log" "$W/error2.log" "$W/server.log" 2>/dev/null)" "$ET"
rm -rf "$RT2"

# --- Tailnet-Tür am Unix-Socket (Spec 065) ---------------------------------------------------------------
# Zweiter pocket-server mit Socket für die Frontdoor; erlaubt ist die eigene Identität dieses Tests (nginx läuft in
# derselben cgroup wie diese Shell, auf dem Server ist es dienst:pocket-frontdoor). tailscaled wird mit curl
# --unix-socket nachgestellt: Host localhost, echter Host in X-Forwarded-Host.
SP3=18010 SPP3=18011 FP3=18100
RT3="$(mktemp -d)"
ME="$(cd "$REPO/server" && "$PYTHON" -c 'import os, peer; print(peer.identify(os.getpid(), os.getuid()))')"
(cd "$REPO/server" && exec env PDC_INBOX_CMD=true PDC_DATA="$W/data3" PDC_TOKEN=geraet PDC_CARD_TOKEN=karte PDC_AGENT=echo \
  PDC_STT=none PDC_ALLOWED_LOGINS="$LOGIN" PDC_GITHUB_CREDENTIAL_FILE="$W/cred/github-oauth" \
  PDC_WEB_ORIGIN=https://knoten.example.invalid PDC_SITES_FILE="$W/out3/sites.json" \
  PDC_FRONTDOOR_SOCKET="$RT3/srv.sock" PDC_FRONTDOOR_PEER="$ME" \
  PDC_PORT=$SP3 PDC_PUBLIC_PORT=$SPP3 "$PYTHON" serve.py >"$W/server3.log" 2>&1) & pids+=($!)
render3() {   # render3 <entrance>
  rm -rf "$W/out3" "$RT3/rt"; mkdir -p "$RT3/rt"
  python3 -I "$REPO/host/lib/frontdoor.py" render --sites-dir "$W/sites" --root "$W/home" --out-dir "$W/out3" \
    --port $FP3 --public-port $((FP3 + 1)) --server-port $SP3 --server-public-port $SPP3 --runtime-dir "$RT3/rt" \
    --mime-types "$MIME" --access-log off --entrance "$1" --tailnet-socket "$RT3/ts.sock" --server-socket "$RT3/srv.sock"
}
render3 separate
if "$NGX" -e stderr -t -q -c "$W/out3/nginx.conf"; then ok "Socket: nginx -t"; else fail "Socket: nginx -t"; fi
"$NGX" -e "$W/error3.log" -c "$W/out3/nginx.conf" -g 'daemon off;' & ngx3=$!; pids+=("$ngx3")
for _ in $(seq 50); do [[ -S $RT3/ts.sock && -S $RT3/srv.sock ]] && curl -s -o /dev/null "http://127.0.0.1:$SP3/health" && break; sleep 0.2; done
ts3() { local p="$1"; shift; curl -s --unix-socket "$RT3/ts.sock" -H "X-Forwarded-Host: knoten.example.invalid" "$@" "http://localhost$p"; }
expect "Socket: Tailnet über den Socket" "$(ts3 /concierge/api/inbox -o /dev/null -w '%{http_code}' "${TS[@]}")" 200
expect "Socket: Geräte-API über den Socket" "$(ts3 /inbox -o /dev/null -w '%{http_code}' "${TS[@]}" -H 'X-Token: geraet')" 200
echo_s="$(ts3 /dienst/x "${TS[@]}")"
has "Socket: Host aus X-Forwarded-Host beim Dienst" "$echo_s" '"host": "knoten.example.invalid"'
has "Socket: Identität beim Dienst" "$echo_s" "\"tailscale-user-login\": \"$LOGIN\""
expect "Socket: Funnel-Kennung am Tailnet-Socket → 404" "$(ts3 /concierge/api/inbox -o /dev/null -w '%{http_code}' "${TS[@]}" -H 'Tailscale-Funnel-Request: ?1')" 404
expect "Socket: kein Tailnet-Port 127.0.0.1:$FP3 mehr" "$(curl -s -o /dev/null -w '%{http_code}' "${TS[@]}" "http://127.0.0.1:$FP3/concierge/api/inbox")" 000
# gefälschte Kopfzeilen direkt an pocket-server über TCP (jede Rolle könnte das): kein Tailnet mehr
expect "Socket: TCP mit Tailscale-Login → 403" "$(curl -s -o /dev/null -w '%{http_code}' "${TS[@]}" "http://127.0.0.1:$SP3/concierge/api/inbox")" 403
expect "Socket: TCP mit Login und X-PDC-Zone tailnet → 403" "$(curl -s -o /dev/null -w '%{http_code}' "${TS[@]}" -H 'X-PDC-Zone: tailnet' -H 'X-Token: geraet' "http://127.0.0.1:$SP3/inbox")" 403
expect "Socket: TCP lokal ohne Kopfzeilen (/health) bleibt" "$(curl -s -o /dev/null -w '%{http_code}' "http://127.0.0.1:$SP3/health")" 200
expect "Socket: öffentlicher Eingang bleibt an TCP" "$(curl -s -o /dev/null -w '%{http_code}' "${PUB[@]}" "http://127.0.0.1:$((FP3 + 1))/login")" 200
echo_p3="$(curl -s "${PUB[@]}" -H "Tailscale-User-Login: $LOGIN" -H "Cookie: $(gh_session)" "http://127.0.0.1:$((FP3 + 1))/offen/x")"
hasnt "Socket: öffentlich keine Tailscale-Identität beim Dienst" "$echo_p3" "tailscale-user-login"
kill "$ngx3" 2>/dev/null; wait "$ngx3" 2>/dev/null
# gemeinsamer Eingang am Socket: Funnel-Kennung → öffentlich, sonst Tailnet
render3 shared
if "$NGX" -e stderr -t -q -c "$W/out3/nginx.conf"; then ok "Socket gemeinsam: nginx -t"; else fail "Socket gemeinsam: nginx -t"; fi
"$NGX" -e "$W/error3.log" -c "$W/out3/nginx.conf" -g 'daemon off;' & ngx3=$!; pids+=("$ngx3")
for _ in $(seq 50); do [[ -S $RT3/ts.sock ]] && ts3 /login -o /dev/null && break; sleep 0.2; done
expect "Socket gemeinsam: Tailnet" "$(ts3 /concierge/api/inbox -o /dev/null -w '%{http_code}' "${TS[@]}")" 200
expect "Socket gemeinsam: Funnel mit Login bleibt öffentlich" "$(ts3 /inbox -o /dev/null -w '%{http_code}' "${FUN[@]}" -H "Tailscale-User-Login: $LOGIN" -H 'X-Token: geraet')" 404
expect "Socket gemeinsam: Funnel Anmeldeseite" "$(ts3 /login -o /dev/null -w '%{http_code}' "${FUN[@]}")" 200
expect "Socket gemeinsam: kein Port 127.0.0.1:$FP3" "$(curl -s -o /dev/null -w '%{http_code}' "${TS[@]}" "http://127.0.0.1:$FP3/login")" 000
kill "$ngx3" 2>/dev/null; wait "$ngx3" 2>/dev/null
rm -rf "$RT3"

# --- Protokoll ohne Geheimnisse ----------------------------------------------------------------
log="$(cat "$W/access.log" "$W/error.log" 2>/dev/null)"
has "Zugriffsprotokoll geschrieben" "$log" "/testseite/"
hasnt "Protokoll ohne Cookie" "$log" "${PC#*=}"
hasnt "Protokoll ohne Client-Secret" "$log $(cat "$W/server.log" 2>/dev/null)" "$GHSECRET"
hasnt "Protokoll ohne Query-String" "$log" "a=1"
blog="$log $(cat "$W/broker.log" 2>/dev/null) $(find "$W/rt" "$W/bdata" "$W/brun" -type f -exec cat {} + 2>/dev/null | tr -d '\0')"
hasnt "Unseal-Schlüssel nirgends (Protokoll, Temp, Broker-Daten)" "$blog" "$UNSEAL"

if ((fails)); then
  echo "--- server.log"; tail -20 "$W/server.log"; echo "--- error.log"; tail -20 "$W/error.log"
  echo "--- broker.log"; tail -20 "$W/broker.log"
  printf '\n%d Fehler\n' "$fails"; exit 1
fi
printf '\nAlle Prüfungen bestanden.\n'
