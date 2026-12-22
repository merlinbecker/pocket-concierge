# shellcheck shell=bash
# Prüfungen und Einrichtung des öffentlichen Eingangs über Tailscale Funnel (Spec 008) und des Tailnet-Zugangs
# über tailscale serve. Von setup-host.sh, pocket-status und host/tests/test-funnel.sh eingebunden.
# funnel_unsafe, funnel_configured, funnel_urls, node_can_funnel, funnel_risky, funnel_ports_ours und
# serve_handler_is lesen JSON von stdin.
# setup_funnel braucht log, warn und SERVER_FUNNEL, SERVER_SERVE, SERVER_ENV, FUNNEL_PORT,
# SERVER_PUBLIC_PORT und optional FUNNEL_TARGET_PORT, FRONTDOOR_PORT, FRONTDOOR_PUBLIC_PORT, FRONTDOOR_DIR,
# Ziel ist seit Spec 011 der öffentliche Eingang der Frontdoor
# (FUNNEL_TARGET_PORT), im Rückfall der öffentliche Port von pocket-server. Mit dem gemeinsamen Eingang
# (Spec 015, Teil B) ist FUNNEL_PORT 443 und das Ziel der Verteiler der Frontdoor (FRONTDOOR_PORT); das ist
# nur erlaubt, solange die aktive Frontdoor-Konfiguration das Kennzeichen „# pdc-entry: shared“ trägt.
# Tailnet-Tür (Spec 065): Ziele dürfen statt eines Ports auch `unix:/pfad` sein (tailscale serve/funnel ab 1.x,
# laut `tailscale serve --help` in 1.104); FRONTDOOR_TAILNET_SOCKET ist der Tailnet-Eingang der Frontdoor.

# Endung, an der ein Proxy-Ziel in tailscale serve status --json erkannt wird: Port, URL oder unix:/pfad.
proxy_suffix() {
  case $1 in
    unix:*) printf '%s' "$1" ;;
    *) printf ':%s' "${1##*:}" ;;
  esac
}

# Adresse für tailscale serve/funnel aus Port, URL oder unix:/pfad.
proxy_target() {
  case $1 in
    unix:* | http://*) printf '%s' "$1" ;;
    *) printf 'http://127.0.0.1:%s' "$1" ;;
  esac
}

# stdin: tailscale serve status --json. Exit 0, wenn ein Eintrag mit Funnel auf den privaten
# Port <port> zeigt (HTTP-Proxy oder TCP-Weiterleitung). Dann wäre die Geräte-API öffentlich.
funnel_unsafe() {
  jq -e --arg port "$(proxy_suffix "$1")" '
    [(.AllowFunnel // {}) | to_entries[] | select(.value) | .key] as $open
    | ([(.Web // {}) | to_entries[] | select(.key as $k | $open | index($k))
        | (.value.Handlers // {})[] | (.Proxy // "")
        | select(endswith($port) or contains($port + "/"))] | length) > 0
    or ([(.TCP // {}) | to_entries[] | select((.value.TCPForward // "") | endswith($port))
        | .key as $p | select([$open[] | endswith(":" + $p)] | any)] | length) > 0' >/dev/null 2>&1
}

# stdin: tailscale serve status --json. Exit 0, wenn Funnel auf <funnel-port> genau auf den
# öffentlichen Port <public-port> des Servers zeigt (der Eingang ist eingerichtet).
funnel_configured() {
  jq -e --arg fp ":$1" --arg pp "$(proxy_suffix "$2")" '
    . as $c
    | [(.AllowFunnel // {}) | to_entries[] | select(.value and (.key | endswith($fp))) | .key] as $keys
    | [$keys[] as $k | ((($c.Web // {})[$k].Handlers // {})["/"].Proxy // "") | endswith($pp)] | any' >/dev/null 2>&1
}

# stdin: tailscale serve status --json. Gibt die öffentlichen Adressen aus, die auf <public-port> zeigen.
funnel_urls() {
  jq -r --arg pp "$(proxy_suffix "$1")" '
    . as $c
    | (.AllowFunnel // {}) | to_entries[] | select(.value) | .key
    | select([(($c.Web // {})[.].Handlers // {})[] | (.Proxy // "") | endswith($pp)] | any)
    | "https://" + sub(":443$"; "") + "/"' 2>/dev/null
}

# stdin: tailscale status --json. Exit 0, wenn der Knoten Funnel nutzen darf
# (Fähigkeiten "funnel" und "https", wie ipn.NodeCanFunnel in Tailscale).
node_can_funnel() {
  jq -e '.Self as $s
    | (($s.CapMap // {}) | has("funnel") and has("https"))
      or ((($s.Capabilities // []) | index("funnel")) != null and (($s.Capabilities // []) | index("https")) != null)' \
    >/dev/null 2>&1
}

# Ausgabe von tailscale serve status --json; leer, wenn Tailscale fehlt oder nicht antwortet.
serve_json() {
  command -v tailscale >/dev/null 2>&1 || return 0
  timeout 10 tailscale serve status --json 2>/dev/null || true
}

# Exit 0, wenn die aktive Frontdoor-Konfiguration den gemeinsamen Eingang hat (Zone aus Kopfzeilen).
funnel_frontdoor_shared() {
  grep -qsx '# pdc-entry: shared' "${FRONTDOOR_DIR:-/etc/pocket-concierge/frontdoor}/nginx.conf"
}

# stdin: tailscale serve status --json. Exit 0, wenn Funnel auf einen Eingang ohne Zonentrennung zeigt:
# auf pocket-server (privater Port) oder auf die Frontdoor (FRONTDOOR_PORT), deren aktive Konfiguration
# keinen gemeinsamen Eingang hat (dann ist dort der Tailnet-Block). Dann muss der Dienst stoppen.
funnel_risky() {
  local status
  status="$(cat)"
  [[ -n $status ]] || return 1
  printf '%s' "$status" | funnel_unsafe "$SERVER_PORT" && return 0
  [[ -n ${FRONTDOOR_PORT:-} ]] || return 1
  if [[ -n ${FRONTDOOR_TAILNET_SOCKET:-} ]] && printf '%s' "$status" | funnel_unsafe "unix:$FRONTDOOR_TAILNET_SOCKET"; then
    funnel_frontdoor_shared || return 0   # Spec 065: Funnel auf den Tailnet-Block am Socket
  fi
  printf '%s' "$status" | funnel_unsafe "$FRONTDOOR_PORT" || return 1
  ! funnel_frontdoor_shared
}

# Unsere lokalen Ziele als regulärer Ausdruck (pocket-server öffentlich, Frontdoor).
our_targets_re() {
  local p re="" sock="${FRONTDOOR_TAILNET_SOCKET:-}"
  for p in "$SERVER_PUBLIC_PORT" "${FUNNEL_TARGET_PORT:-}" "${FRONTDOOR_PORT:-}" "${FRONTDOOR_PUBLIC_PORT:-}"; do
    [[ $p =~ ^[0-9]+$ ]] && re="${re:+$re|}$p"
  done
  re=":($re)/?$"
  # Spec 065: auch der Tailnet-Socket der Frontdoor (Punkte maskiert; Pfade nur aus A–Z, a–z, 0–9, ._/@+-)
  sock="${sock//./\\.}"
  [[ -n $sock ]] && re="$re|^unix:${sock//+/\\+}$"
  printf '%s' "$re"
}

# stdin: tailscale serve status --json. Gibt die Ports aus, auf denen Funnel an ist und auf eines unserer
# Ziele zeigt (eine Zeile je Port).
funnel_ports_ours() {
  jq -r --arg re "$(our_targets_re)" '
    . as $c
    | (.AllowFunnel // {}) | to_entries[] | select(.value) | .key as $k
    | select([(($c.Web // {})[$k].Handlers // {})[] | (.Proxy // "") | test($re)] | any)
    | $k | split(":") | last' 2>/dev/null
}

# stdin: tailscale serve status --json. Exit 0, wenn der Handler „/“ auf Port <port> auf 127.0.0.1:<ziel> zeigt.
serve_handler_is() {
  jq -e --arg p ":$1" --arg t "$(proxy_suffix "$2")" '
    [(.Web // {}) | to_entries[] | select(.key | endswith($p))
     | ((.value.Handlers // {})["/"].Proxy // "") | (endswith($t) or endswith($t + "/"))] | any' >/dev/null 2>&1
}

remove_funnel() {
  local port="${1:-$FUNNEL_PORT}"
  if timeout 30 tailscale funnel --yes --https="$port" off >/dev/null 2>&1; then
    log "pocket-server: öffentlicher Eingang (Funnel auf Port $port) entfernt"
  else
    warn "pocket-server: Funnel ließ sich nicht entfernen. Von Hand: tailscale funnel --https=$port off"
  fi
}

# Alle Funnel-Einträge entfernen, die auf unsere Ziele zeigen; mit <ausser> bleibt dieser Port.
remove_our_funnels() {
  local keep="${1:-}" p
  for p in $(serve_json | funnel_ports_ours); do
    [[ $p == "$keep" ]] || remove_funnel "$p"
  done
}

# Vor dem Neuerzeugen der Frontdoor mit getrennten Eingängen: Funnel auf den Frontdoor-Port (gemeinsamer
# Eingang) abschalten, damit dort nie der Tailnet-Block öffentlich wird.
funnel_release_frontdoor() {
  command -v tailscale >/dev/null 2>&1 || return 0
  [[ -n ${FRONTDOOR_PORT:-} ]] || return 0
  local status p
  status="$(serve_json)"
  for p in $(printf '%s' "$status" | FRONTDOOR_PUBLIC_PORT="" FUNNEL_TARGET_PORT="" SERVER_PUBLIC_PORT="$FRONTDOOR_PORT" funnel_ports_ours); do
    log "pocket-server: gemeinsamer Eingang wird abgebaut (Funnel auf Port $p → $FRONTDOOR_PORT)"
    remove_funnel "$p"
  done
}

# Tailnet-Zugang: tailscale serve 443 → Frontdoor bzw. pocket-server. Ändert nur, wenn der Handler abweicht;
# ein vorhandener Handler mit Funnel (gemeinsamer Eingang) bleibt so (tailscale serve schaltet Funnel ab).
# Braucht SERVER_SERVE, SERVER_URL, FRONTDOOR_ACTIVE, FRONTDOOR_PORT.
serve_tailnet() {
  local target="$SERVER_URL" status certs
  # Spec 065: mit Tailnet-Tür unix:<socket der Frontdoor>, sonst ihr Port
  ((${FRONTDOOR_ACTIVE:-0})) && target="${SERVE_TAILNET_TARGET:-http://127.0.0.1:$FRONTDOOR_PORT}"
  if [[ $SERVER_SERVE != tailscale ]]; then
    log "pocket-server: kein tailscale serve (POCKET_CONCIERGE_SERVER_SERVE=$SERVER_SERVE)"
    return 0
  fi
  if ! command -v tailscale >/dev/null 2>&1 || ! tailscale status >/dev/null 2>&1; then
    warn "pocket-server: Tailscale nicht verbunden, die Web-UI ist nur auf dem Server selbst erreichbar."
    return 0
  fi
  certs="$(timeout 10 tailscale status --json 2>/dev/null | jq -r '(.CertDomains // []) | length' 2>/dev/null || true)"
  if [[ ${certs:-0} =~ ^[1-9] ]]; then
    status="$(serve_json)"
    if printf '%s' "$status" | serve_handler_is 443 "$target"; then
      log "pocket-server: im Tailnet per HTTPS erreichbar über $target, unverändert"
      return 0
    fi
    timeout 10 tailscale serve --yes --http=80 off >/dev/null 2>&1 || true
    if timeout 30 tailscale serve --bg --yes --https=443 "$target" >/dev/null 2>&1; then
      log "pocket-server: im Tailnet per HTTPS erreichbar über $target (Adresse: tailscale serve status)"
    else
      warn "pocket-server: tailscale serve (HTTPS) fehlgeschlagen. Von Hand: tailscale serve --bg --https=443 $target"
    fi
  else
    warn "pocket-server: HTTPS-Zertifikate sind im Tailnet nicht aktiviert (Tailscale-Admin-Konsole → DNS → HTTPS Certificates)."
    warn "Ohne HTTPS erlaubt der Browser kein Mikrofon; die Texteingabe geht per HTTP im Tailnet. Nach dem Aktivieren: sudo pocket-update"
    if timeout 30 tailscale serve --bg --yes --http=80 "$target" >/dev/null 2>&1; then
      log "pocket-server: im Tailnet per HTTP erreichbar (Adresse: tailscale serve status)"
    else
      warn "pocket-server: tailscale serve (HTTP) fehlgeschlagen; die Web-UI ist nur auf dem Server selbst erreichbar."
    fi
  fi
}

# Öffentlicher Eingang (Spec 008, 011, 015): Funnel <FUNNEL_PORT> → 127.0.0.1:<FUNNEL_TARGET_PORT>.
# Nur wenn eingeschaltet, HTTPS aktiv und Funnel erlaubt. Ohne gültige GitHub-Zugangsdaten hält pocket-server den
# öffentlichen Eingang selbst geschlossen (404, Anmeldeseite „nicht eingerichtet“), es gibt also nichts zum
# Anmelden; die Adresse (Port 8443) bleibt dafür stabil für den Rückruf von GitHub.
# Ziel Frontdoor-Port (gemeinsamer Eingang) nur mit Kennzeichen in der aktiven Konfiguration.
# Danach werden alte Funnel-Einträge auf anderen Ports entfernt, die auf unsere Ziele zeigen.
setup_funnel() {
  command -v tailscale >/dev/null 2>&1 || return 0
  local serve_status ts_status certs lacking="" target="${FUNNEL_TARGET_PORT:-$SERVER_PUBLIC_PORT}"
  serve_status="$(serve_json)"
  if [[ $SERVER_FUNNEL != 1 ]]; then
    remove_our_funnels
    return 0
  fi
  if [[ $SERVER_SERVE != tailscale ]]; then
    lacking="POCKET_CONCIERGE_SERVER_SERVE=tailscale"
  elif ! tailscale status >/dev/null 2>&1; then
    lacking="eine Verbindung zu Tailscale"
  elif [[ $target == "${FRONTDOOR_PORT:-}" || ( -n ${FRONTDOOR_TAILNET_SOCKET:-} && $target == "unix:$FRONTDOOR_TAILNET_SOCKET" ) ]] &&
    ! funnel_frontdoor_shared; then
    lacking="eine Frontdoor mit gemeinsamem Eingang (Konfiguration ohne Kennzeichen pdc-entry: shared)"
  else
    ts_status="$(timeout 10 tailscale status --json 2>/dev/null || true)"
    certs="$(printf '%s' "$ts_status" | jq -r '(.CertDomains // []) | length' 2>/dev/null || true)"
    if ! [[ ${certs:-0} =~ ^[1-9] ]]; then
      lacking="HTTPS-Zertifikate im Tailnet (Admin-Konsole → DNS → HTTPS Certificates)"
    elif ! printf '%s' "$ts_status" | node_can_funnel; then
      lacking='das Knotenattribut "funnel" in der Tailnet-Policy (nodeAttrs, siehe docs/poc-setup.md)'
    fi
  fi
  if [[ -n $lacking ]]; then
    warn "pocket-server: kein öffentlicher Eingang (Funnel), es fehlt $lacking. Der Tailnet-Zugang bleibt wie bisher."
    remove_our_funnels
    return 0
  fi
  if printf '%s' "$serve_status" | funnel_configured "$FUNNEL_PORT" "$target"; then
    log "pocket-server: öffentlicher Eingang (Funnel auf Port $FUNNEL_PORT → $target) ist eingerichtet, unverändert"
  elif timeout 30 tailscale funnel --bg --yes --https="$FUNNEL_PORT" "$(proxy_target "$target")" >/dev/null 2>&1; then
    log "pocket-server: öffentlich erreichbar per Funnel auf Port $FUNNEL_PORT → $target, nur öffentliche Seiten mit Login (Adresse: pocket-status)"
  else
    warn "pocket-server: tailscale funnel fehlgeschlagen. Von Hand: tailscale funnel --bg --https=$FUNNEL_PORT $(proxy_target "$target")"
    return 0
  fi
  remove_our_funnels "$FUNNEL_PORT"
}
