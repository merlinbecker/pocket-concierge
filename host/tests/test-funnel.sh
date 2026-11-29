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
cat > "$W/bin/tailscale" <<FAKE
#!/usr/bin/env bash
case "\$*" in
  "status") exit "\$(cat "$W/up")" ;;
  "status --json") cat "$W/status.json" ;;
  "serve status --json") cat "$W/serve.json" ;;
  funnel*) echo "\$*" >> "$W/calls"
           if [[ "\$*" == *off* ]]; then cp "$W/serve_only.json" "$W/serve.json"; else cp "$W/good.json" "$W/serve.json"; fi ;;
esac
FAKE
chmod +x "$W/bin/tailscale"
PATH="$W/bin:$PATH"
printf '%s' "$serve_only" > "$W/serve_only.json"
printf '%s' "$good" > "$W/good.json"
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

reset "$serve_only" "$caps" nein
out="$(setup_funnel 2>&1)"
if [[ -z $(calls) && $out == *"pocket-web-password"* ]]; then ok "ohne Hash: nichts öffentlich, Befehl genannt"; else fail "ohne Hash ($(calls)) $out"; fi
reset "$good" "$caps" nein
setup_funnel >/dev/null 2>&1
if [[ $(calls) == *"--https=8443 off"* ]]; then ok "ohne Hash: vorhandener Funnel entfernt"; else fail "ohne Hash: vorhandener Funnel entfernt"; fi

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
printf '%s' "$good_fd" > "$W/good.json"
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

if ((fails)); then printf '\n%d Fehler\n' "$fails"; exit 1; fi
printf '\nAlle Tests bestanden.\n'
