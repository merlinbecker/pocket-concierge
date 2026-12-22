#!/usr/bin/env bash
# shellcheck disable=SC2034  # Variablen liest setup_funnel aus host/lib/funnel.sh
# Test der Funnel-Prüfungen (host/lib/funnel.sh) gegen Beispiel-JSON. Braucht nur jq, kein Tailscale.
#
#   bash host/tests/test-funnel.sh

set -uo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=/dev/null  # host/lib/funnel.sh
source "$HERE/../lib/funnel.sh"

fails=0
ok() { printf 'ok   %s\n' "$1"; }
fail() { printf 'FAIL %s\n' "$1"; fails=$((fails + 1)); }
yes_() { if printf '%s' "$2" | "${@:3}"; then ok "$1"; else fail "$1"; fi; }
no_() { if printf '%s' "$2" | "${@:3}"; then fail "$1"; else ok "$1"; fi; }

H="knoten.example.invalid"   # Platzhalter für den DNS-Namen des Knotens
serve_only='{"TCP":{"443":{"HTTPS":true}},"Web":{"'$H':443":{"Handlers":{"/":{"Proxy":"http://127.0.0.1:8000"}}}}}'
good='{"TCP":{"443":{"HTTPS":true},"8443":{"HTTPS":true}},
  "Web":{"'$H':443":{"Handlers":{"/":{"Proxy":"http://127.0.0.1:8000"}}},
         "'$H':8443":{"Handlers":{"/":{"Proxy":"http://127.0.0.1:8001"}}}},
  "AllowFunnel":{"'$H':8443":true}}'
bad_web='{"TCP":{"443":{"HTTPS":true}},"Web":{"'$H':443":{"Handlers":{"/":{"Proxy":"http://127.0.0.1:8000"}}}},"AllowFunnel":{"'$H':443":true}}'
bad_path='{"Web":{"'$H':10000":{"Handlers":{"/geraete":{"Proxy":"http://127.0.0.1:8000/inbox"}}}},"AllowFunnel":{"'$H':10000":true}}'
bad_tcp='{"TCP":{"8443":{"TCPForward":"127.0.0.1:8000"}},"AllowFunnel":{"'$H':8443":true}}'
off_flag='{"Web":{"'$H':8443":{"Handlers":{"/":{"Proxy":"http://127.0.0.1:8001"}}}},"AllowFunnel":{"'$H':8443":false}}'
other_port='{"Web":{"'$H':10000":{"Handlers":{"/":{"Proxy":"http://127.0.0.1:8001"}}}},"AllowFunnel":{"'$H':10000":true}}'

no_  "nur Serve: nicht gefährlich" "$serve_only" funnel_unsafe 8000
no_  "Funnel auf öffentlichen Port: nicht gefährlich" "$good" funnel_unsafe 8000
yes_ "Funnel auf privaten Port (443): gefährlich" "$bad_web" funnel_unsafe 8000
yes_ "Funnel mit Pfad auf privaten Port: gefährlich" "$bad_path" funnel_unsafe 8000
yes_ "Funnel als TCP-Weiterleitung auf privaten Port: gefährlich" "$bad_tcp" funnel_unsafe 8000
no_  "AllowFunnel false: nicht gefährlich" "$off_flag" funnel_unsafe 8001
no_  "leere Ausgabe: nicht gefährlich" "" funnel_unsafe 8000

yes_ "eingerichtet: 8443 → 8001" "$good" funnel_configured 8443 8001
no_  "nicht eingerichtet: nur Serve" "$serve_only" funnel_configured 8443 8001
no_  "nicht eingerichtet: falscher Port" "$good" funnel_configured 10000 8001
no_  "nicht eingerichtet: AllowFunnel false" "$off_flag" funnel_configured 8443 8001
yes_ "eingerichtet: 10000 → 8001" "$other_port" funnel_configured 10000 8001
no_  "nicht eingerichtet: zeigt auf privaten Port" "$bad_web" funnel_configured 443 8001

url="$(printf '%s' "$good" | funnel_urls 8001)"
if [[ $url == "https://$H:8443/" ]]; then ok "Adresse"; else fail "Adresse: $url"; fi
url="$(printf '%s' "$serve_only" | funnel_urls 8001)"
if [[ -z $url ]]; then ok "keine Adresse ohne Funnel"; else fail "keine Adresse ohne Funnel: $url"; fi

yes_ "Fähigkeit über CapMap" '{"Self":{"CapMap":{"funnel":null,"https":null}}}' node_can_funnel
yes_ "Fähigkeit über Capabilities" '{"Self":{"Capabilities":["https","funnel"]}}' node_can_funnel
no_  "ohne funnel" '{"Self":{"CapMap":{"https":null}}}' node_can_funnel
no_  "ohne https" '{"Self":{"CapMap":{"funnel":null}}}' node_can_funnel
no_  "ohne Self" '{}' node_can_funnel

# --- setup_funnel mit einer Attrappe für tailscale ---------------------------------
W="$(mktemp -d)"
trap 'rm -rf "$W"' EXIT
mkdir -p "$W/bin"
# Attrappe mit Zustand: serve/funnel ändern serve.json wie tailscale (serve schaltet Funnel auf dem Port ab,
# funnel setzt Handler und Funnel, „off“ entfernt beides).
cat > "$W/bin/tailscale" <<FAKE
#!/usr/bin/env bash
S="$W/serve.json"
case "\$*" in
  "status") exit "\$(cat "$W/up")" ;;
  "status --json") cat "$W/status.json"; exit 0 ;;
  "serve status --json") cat "\$S"; exit 0 ;;
esac
echo "\$*" >> "$W/calls"
kind="\$1"; shift
port=""; target=""; off=0
for a in "\$@"; do
  case \$a in --https=*) port="\${a#--https=}" ;; --http=*) port="http:\${a#--http=}" ;; off) off=1 ;; http://* | unix:*) target="\$a" ;; esac
done
[[ \$port == http:* ]] && exit 0
[[ -s \$S ]] || echo '{}' > "\$S"
key="$H:\$port"
if ((off)); then
  jq --arg k "\$key" 'del(.Web[\$k]) | del(.AllowFunnel[\$k])' "\$S" > "\$S.n"
elif [[ \$kind == funnel ]]; then
  jq --arg k "\$key" --arg t "\$target" '.Web[\$k] = {"Handlers":{"/":{"Proxy":\$t}}} | .AllowFunnel[\$k] = true' "\$S" > "\$S.n"
else
  jq --arg k "\$key" --arg t "\$target" '.Web[\$k] = {"Handlers":{"/":{"Proxy":\$t}}} | del(.AllowFunnel[\$k])' "\$S" > "\$S.n"
fi
mv "\$S.n" "\$S"
FAKE
chmod +x "$W/bin/tailscale"
PATH="$W/bin:$PATH"
log() { printf 'LOG %s\n' "$*"; }
warn() { printf 'WARN %s\n' "$*"; }
SERVER_SERVE=tailscale FUNNEL_PORT=8443 SERVER_PUBLIC_PORT=8001 SERVER_ENV="$W/server.env"
caps='{"CertDomains":["x"],"Self":{"CapMap":{"funnel":null,"https":null}}}'
reset() {  # reset <serve.json> <status.json> <hash ja|nein>
  printf '%s' "$1" > "$W/serve.json"; printf '%s' "$2" > "$W/status.json"; echo 0 > "$W/up"; : > "$W/calls"
  if [[ $3 == ja ]]; then echo "PDC_WEB_PASSWORD_HASH='\$argon2id\$v=19\$x'" > "$W/server.env"; else echo "PDC_WEB_PASSWORD_HASH=" > "$W/server.env"; fi
}
calls() { cat "$W/calls"; }

SERVER_FUNNEL=1
reset "$serve_only" "$caps" ja
out="$(setup_funnel 2>&1)"
if [[ $(calls) == "funnel --bg --yes --https=8443 http://127.0.0.1:8001" ]]; then ok "an: Funnel eingerichtet"; else fail "an: Funnel eingerichtet ($(calls))"; fi
: > "$W/calls"
out="$(setup_funnel 2>&1)"
if [[ -z $(calls) && $out == *unverändert* ]]; then ok "an: zweiter Lauf ändert nichts"; else fail "an: zweiter Lauf ändert nichts ($(calls))"; fi

# Ohne Passwort und ohne GitHub: Funnel trotzdem (Adresse bleibt stabil); pocket-server hält den Eingang zu.
reset "$serve_only" "$caps" nein
setup_funnel >/dev/null 2>&1
if [[ $(calls) == "funnel --bg --yes --https=8443 http://127.0.0.1:8001" ]]; then ok "ohne Anmeldung: Funnel bleibt eingerichtet (Server hält zu)"; else fail "ohne Anmeldung ($(calls))"; fi

reset "$serve_only" '{"CertDomains":["x"],"Self":{"CapMap":{"https":null}}}' ja
out="$(setup_funnel 2>&1)"
if [[ -z $(calls) && $out == *'"funnel"'* ]]; then ok "ohne Policy-Attribut: nichts öffentlich, Meldung"; else fail "ohne Policy-Attribut"; fi
reset "$serve_only" '{"CertDomains":[],"Self":{"CapMap":{"funnel":null,"https":null}}}' ja
out="$(setup_funnel 2>&1)"
if [[ -z $(calls) && $out == *HTTPS-Zertifikate* ]]; then ok "ohne HTTPS: nichts öffentlich, Meldung"; else fail "ohne HTTPS"; fi
reset "$serve_only" "" ja
echo 1 > "$W/up"
out="$(setup_funnel 2>&1)"
if [[ -z $(calls) && $out == *Verbindung* ]]; then ok "Tailscale getrennt: nichts öffentlich"; else fail "Tailscale getrennt"; fi

SERVER_FUNNEL=0
reset "$good" "$caps" ja
out="$(setup_funnel 2>&1)"
if [[ $(calls) == "funnel --yes --https=8443 off" ]]; then ok "aus: vorhandener Funnel entfernt"; else fail "aus: Funnel entfernt ($(calls))"; fi
reset "$serve_only" "$caps" ja
setup_funnel >/dev/null 2>&1
if [[ -z $(calls) ]]; then ok "aus: ohne Funnel nichts zu tun"; else fail "aus: ohne Funnel nichts zu tun"; fi

# --- Frontdoor (Spec 011): Funnel auf den öffentlichen Eingang der Frontdoor -------------
good_fd='{"Web":{"'$H':443":{"Handlers":{"/":{"Proxy":"http://127.0.0.1:8080"}}},"'$H':8443":{"Handlers":{"/":{"Proxy":"http://127.0.0.1:8081"}}}},"AllowFunnel":{"'$H':8443":true}}'
bad_fd='{"Web":{"'$H':443":{"Handlers":{"/":{"Proxy":"http://127.0.0.1:8080"}}}},"AllowFunnel":{"'$H':443":true}}'
yes_ "Funnel auf privaten Frontdoor-Port: gefährlich" "$bad_fd" funnel_unsafe 8080
no_  "Funnel auf öffentlichen Frontdoor-Port: nicht gefährlich" "$good_fd" funnel_unsafe 8080
no_  "Funnel auf öffentlichen Frontdoor-Port: privater Server-Port sicher" "$good_fd" funnel_unsafe 8000
yes_ "Frontdoor: eingerichtet 8443 → 8081" "$good_fd" funnel_configured 8443 8081
FUNNEL_TARGET_PORT=8081
SERVER_FUNNEL=1
reset "$good" "$caps" ja   # alter Eintrag 8443 → 8001 (Spec 008)
setup_funnel >/dev/null 2>&1
if [[ $(calls) == "funnel --bg --yes --https=8443 http://127.0.0.1:8081" ]]; then ok "Frontdoor: alter Funnel umgestellt"; else fail "Frontdoor: alter Funnel umgestellt ($(calls))"; fi
: > "$W/calls"
out="$(setup_funnel 2>&1)"
if [[ -z $(calls) && $out == *unverändert* ]]; then ok "Frontdoor: zweiter Lauf ändert nichts"; else fail "Frontdoor: zweiter Lauf ($(calls))"; fi
SERVER_FUNNEL=0
reset "$good_fd" "$caps" ja
setup_funnel >/dev/null 2>&1
if [[ $(calls) == "funnel --yes --https=8443 off" ]]; then ok "Frontdoor aus: Funnel entfernt"; else fail "Frontdoor aus: Funnel entfernt ($(calls))"; fi
reset "$good" "$caps" ja
setup_funnel >/dev/null 2>&1
if [[ $(calls) == "funnel --yes --https=8443 off" ]]; then ok "aus: auch alter Eintrag auf pocket-server entfernt"; else fail "aus: alter Eintrag ($(calls))"; fi

# --- Gemeinsamer Eingang auf 443 (Spec 015, Teil B) ------------------------------------------------------
FRONTDOOR_DIR="$W/fd" FRONTDOOR_PORT=8080 FRONTDOOR_PUBLIC_PORT=8081 SERVER_PORT=8000 SERVER_URL=http://127.0.0.1:8000
mkdir -p "$FRONTDOOR_DIR"
mark() { if [[ $1 == an ]]; then printf '# pdc-entry: shared\n# Von Pocket Concierge erzeugt\n' > "$FRONTDOOR_DIR/nginx.conf"; else echo '# getrennt' > "$FRONTDOOR_DIR/nginx.conf"; fi; }
shared_on='{"Web":{"'$H':443":{"Handlers":{"/":{"Proxy":"http://127.0.0.1:8080"}}}},"AllowFunnel":{"'$H':443":true}}'
shared_srv='{"Web":{"'$H':443":{"Handlers":{"/":{"Proxy":"http://127.0.0.1:8000"}}}},"AllowFunnel":{"'$H':443":true}}'
mark aus
yes_ "Funnel 443 → Frontdoor ohne Kennzeichen: Stopp" "$shared_on" funnel_risky
no_  "Funnel 8443 → öffentlicher Frontdoor-Eingang: in Ordnung" "$good_fd" funnel_risky
mark an
no_  "Funnel 443 → Frontdoor mit Kennzeichen: in Ordnung" "$shared_on" funnel_risky
yes_ "Funnel → pocket-server privat: Stopp, auch mit Kennzeichen" "$shared_srv" funnel_risky
no_  "nur Serve: in Ordnung" "$serve_only" funnel_risky

state() { cat "$W/serve.json"; }
FRONTDOOR_ACTIVE=1 SERVER_FUNNEL=1
# Umstellung 8443 → 443: Frontdoor schon mit Kennzeichen, Passwort fehlt (Modus github)
reset "$good_fd" "$caps" nein
FUNNEL_PORT=443 FUNNEL_TARGET_PORT=8080
serve_tailnet >/dev/null 2>&1
if [[ -z $(calls) ]]; then ok "443: Serve-Handler 443 → 8080 bleibt"; else fail "443: Serve-Handler ($(calls))"; fi
setup_funnel >/dev/null 2>&1
if [[ $(calls) == $'funnel --bg --yes --https=443 http://127.0.0.1:8080\nfunnel --yes --https=8443 off' ]]; then
  ok "443: Funnel auf 443, alter Eintrag 8443 entfernt"; else fail "443: Umstellung ($(calls))"; fi
yes_ "443: eingerichtet 443 → 8080" "$(state)" funnel_configured 443 8080
no_  "443: kein Funnel mehr auf 8443" "$(state)" funnel_configured 8443 8081
no_  "443: danach keine Gefahr" "$(state)" funnel_risky
: > "$W/calls"
serve_tailnet >/dev/null 2>&1
setup_funnel >/dev/null 2>&1
if [[ -z $(calls) ]]; then ok "443: zweiter Lauf ändert nichts"; else fail "443: zweiter Lauf ($(calls))"; fi
url="$(state | funnel_urls 8080)"
if [[ $url == "https://$H/" ]]; then ok "443: Adresse ohne Port"; else fail "443: Adresse $url"; fi

# Ohne Kennzeichen kein Funnel auf den Frontdoor-Port
mark aus
reset "$good_fd" "$caps" nein
out="$(setup_funnel 2>&1)"
no_ "443 ohne Kennzeichen: kein Funnel auf 8080" "$(state)" funnel_configured 443 8080
has_msg() { if [[ $2 == *"$3"* ]]; then ok "$1"; else fail "$1 ($2)"; fi; }
has_msg "443 ohne Kennzeichen: Meldung" "$out" "pdc-entry"

# Rückweg 443 → 8443: erst Funnel abschalten, dann Frontdoor getrennt, Serve, Funnel 8443
mark an
reset "$shared_on" "$caps" ja
funnel_release_frontdoor >/dev/null 2>&1
if [[ $(calls) == "funnel --yes --https=443 off" ]]; then ok "Rückweg: Funnel 443 zuerst abgeschaltet"; else fail "Rückweg: Abschalten ($(calls))"; fi
mark aus
FUNNEL_PORT=8443 FUNNEL_TARGET_PORT=8081
serve_tailnet >/dev/null 2>&1
setup_funnel >/dev/null 2>&1
yes_ "Rückweg: Serve 443 → 8080 ohne Funnel" "$(state)" serve_handler_is 443 8080
no_  "Rückweg: kein Funnel auf 443" "$(state)" funnel_configured 443 8080
yes_ "Rückweg: Funnel 8443 → 8081" "$(state)" funnel_configured 8443 8081
no_  "Rückweg: keine Gefahr" "$(state)" funnel_risky
: > "$W/calls"
funnel_release_frontdoor >/dev/null 2>&1
if [[ -z $(calls) ]]; then ok "getrennt: Abbau ändert nichts"; else fail "getrennt: Abbau ($(calls))"; fi

# Funnel aus: auch 443 wird abgebaut
mark an
SERVER_FUNNEL=0 FUNNEL_PORT=443 FUNNEL_TARGET_PORT=8080
reset "$shared_on" "$caps" ja
setup_funnel >/dev/null 2>&1
if [[ $(calls) == "funnel --yes --https=443 off" ]]; then ok "aus: gemeinsamer Eingang entfernt"; else fail "aus: 443 ($(calls))"; fi

# --- Tailnet-Tür am Unix-Socket (Spec 065) ----------------------------------------------------------------
SOCK=/run/pocket-frontdoor/tailscale.sock
FRONTDOOR_TAILNET_SOCKET="$SOCK"
sock_shared='{"Web":{"'$H':443":{"Handlers":{"/":{"Proxy":"unix:'$SOCK'"}}}},"AllowFunnel":{"'$H':443":true}}'
sock_sep='{"Web":{"'$H':443":{"Handlers":{"/":{"Proxy":"unix:'$SOCK'"}}},"'$H':8443":{"Handlers":{"/":{"Proxy":"http://127.0.0.1:8081"}}}},"AllowFunnel":{"'$H':8443":true}}'
if [[ $(proxy_suffix "unix:$SOCK") == "unix:$SOCK" && $(proxy_suffix 8080) == ":8080" && $(proxy_suffix http://127.0.0.1:8080) == ":8080" ]]; then
  ok "Socket: Endung für Ports, URLs und unix:"; else fail "Socket: proxy_suffix"; fi
if [[ $(proxy_target "unix:$SOCK") == "unix:$SOCK" && $(proxy_target 8081) == "http://127.0.0.1:8081" ]]; then
  ok "Socket: Ziel für tailscale"; else fail "Socket: proxy_target"; fi
yes_ "Socket: serve 443 → unix" "$sock_sep" serve_handler_is 443 "unix:$SOCK"
no_  "Socket: serve 443 nicht auf 8080" "$sock_sep" serve_handler_is 443 8080
yes_ "Socket: Funnel 443 → unix eingerichtet" "$sock_shared" funnel_configured 443 "unix:$SOCK"
no_  "Socket: anderer Socket ist nicht eingerichtet" "$sock_shared" funnel_configured 443 "unix:/run/x.sock"
mark aus
yes_ "Socket: Funnel auf den Tailnet-Socket ohne gemeinsamen Eingang → Stopp" "$sock_shared" funnel_risky
no_  "Socket: getrennt, Funnel auf 8081 → in Ordnung" "$sock_sep" funnel_risky
mark an
no_  "Socket: gemeinsamer Eingang am Socket → in Ordnung" "$sock_shared" funnel_risky
url="$(printf '%s' "$sock_shared" | funnel_urls "unix:$SOCK")"
if [[ $url == "https://$H/" ]]; then ok "Socket: Adresse"; else fail "Socket: Adresse $url"; fi

# Umschalten im gemeinsamen Eingang: 8080 → Socket (serve schaltet Funnel ab, setup_funnel setzt ihn wieder)
SERVER_FUNNEL=1 FRONTDOOR_ACTIVE=1 FUNNEL_PORT=443
reset "$shared_on" "$caps" nein
SERVE_TAILNET_TARGET="unix:$SOCK" FUNNEL_TARGET_PORT="unix:$SOCK"
serve_tailnet >/dev/null 2>&1
setup_funnel >/dev/null 2>&1
if [[ $(calls) == $'serve --yes --http=80 off\nserve --bg --yes --https=443 unix:'$SOCK$'\nfunnel --bg --yes --https=443 unix:'$SOCK ]]; then
  ok "Socket: gemeinsamer Eingang umgestellt"; else fail "Socket: Umstellung ($(calls))"; fi
yes_ "Socket: danach Funnel 443 → unix" "$(state)" funnel_configured 443 "unix:$SOCK"
no_  "Socket: danach keine Gefahr" "$(state)" funnel_risky
: > "$W/calls"
serve_tailnet >/dev/null 2>&1
setup_funnel >/dev/null 2>&1
if [[ -z $(calls) ]]; then ok "Socket: zweiter Lauf ändert nichts"; else fail "Socket: zweiter Lauf ($(calls))"; fi
# Rückweg (Schalter 0): wieder auf 8080
SERVE_TAILNET_TARGET="http://127.0.0.1:8080" FUNNEL_TARGET_PORT=8080
serve_tailnet >/dev/null 2>&1
setup_funnel >/dev/null 2>&1
yes_ "Socket Rückweg: Funnel 443 → 8080" "$(state)" funnel_configured 443 8080
# Ohne gemeinsamen Eingang nie Funnel auf den Tailnet-Socket
mark aus
reset "$sock_sep" "$caps" nein
SERVE_TAILNET_TARGET="unix:$SOCK" FUNNEL_TARGET_PORT="unix:$SOCK"
out="$(setup_funnel 2>&1)"
no_ "Socket getrennt: kein Funnel auf den Tailnet-Socket" "$(state)" funnel_configured 443 "unix:$SOCK"
has_msg "Socket getrennt: Meldung" "$out" "pdc-entry"
# Funnel aus: auch der Eintrag auf den Socket gilt als unserer
mark an
SERVER_FUNNEL=0
reset "$sock_shared" "$caps" ja
setup_funnel >/dev/null 2>&1
if [[ $(calls) == "funnel --yes --https=443 off" ]]; then ok "Socket aus: Funnel auf den Socket entfernt"; else fail "Socket aus ($(calls))"; fi
reset "$sock_shared" "$caps" ja
funnel_release_frontdoor >/dev/null 2>&1
if [[ $(calls) == "funnel --yes --https=443 off" ]]; then ok "Socket: Abbau des gemeinsamen Eingangs"; else fail "Socket: Abbau ($(calls))"; fi

if ((fails)); then printf '\n%d Fehler\n' "$fails"; exit 1; fi
printf '\nAlle Tests bestanden.\n'
