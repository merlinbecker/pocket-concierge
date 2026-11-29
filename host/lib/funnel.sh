# shellcheck shell=bash
# Prüfungen und Einrichtung des öffentlichen Eingangs über Tailscale Funnel (Spec 008).
# Von setup-host.sh, pocket-status und host/tests/test-funnel.sh eingebunden.
# funnel_unsafe, funnel_configured, funnel_urls, node_can_funnel lesen JSON von stdin.
# setup_funnel braucht log, warn und SERVER_FUNNEL, SERVER_SERVE, SERVER_ENV, FUNNEL_PORT,
# SERVER_PUBLIC_PORT und optional FUNNEL_TARGET_PORT (setzt setup-host.sh). Ziel ist seit Spec 011 der
# öffentliche Eingang der Frontdoor (FUNNEL_TARGET_PORT), im Rückfall der öffentliche Port von pocket-server.

# stdin: tailscale serve status --json. Exit 0, wenn ein Eintrag mit Funnel auf den privaten
# Port <port> zeigt (HTTP-Proxy oder TCP-Weiterleitung). Dann wäre die Geräte-API öffentlich.
funnel_unsafe() {
  jq -e --arg port ":$1" '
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
  jq -e --arg fp ":$1" --arg pp ":$2" '
    . as $c
    | [(.AllowFunnel // {}) | to_entries[] | select(.value and (.key | endswith($fp))) | .key] as $keys
    | [$keys[] as $k | ((($c.Web // {})[$k].Handlers // {})["/"].Proxy // "") | endswith($pp)] | any' >/dev/null 2>&1
}

# stdin: tailscale serve status --json. Gibt die öffentlichen Adressen aus, die auf <public-port> zeigen.
funnel_urls() {
  jq -r --arg pp ":$1" '
    . as $c
    | (.AllowFunnel // {}) | to_entries[] | select(.value) | .key
    | select([(($c.Web // {})[.].Handlers // {})[] | (.Proxy // "") | endswith($pp)] | any)
    | "https://" + . + "/"' 2>/dev/null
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

has_web_password() {
  grep -Eqs "^PDC_WEB_PASSWORD_HASH=['\"]?[\$]argon2" "$SERVER_ENV"
}

remove_funnel() {
  if timeout 30 tailscale funnel --yes --https="$FUNNEL_PORT" off >/dev/null 2>&1; then
    log "pocket-server: öffentlicher Eingang (Funnel auf Port $FUNNEL_PORT) entfernt"
  else
    warn "pocket-server: Funnel ließ sich nicht entfernen. Von Hand: tailscale funnel --https=$FUNNEL_PORT off"
  fi
}

# stdin: tailscale serve status --json. Exit 0, wenn Funnel auf <funnel-port> auf einen unserer
# öffentlichen Eingänge zeigt (Frontdoor oder pocket-server).
funnel_ours() {
  local status
  status="$(cat)"
  printf '%s' "$status" | funnel_configured "$FUNNEL_PORT" "${FUNNEL_TARGET_PORT:-$SERVER_PUBLIC_PORT}" ||
    printf '%s' "$status" | funnel_configured "$FUNNEL_PORT" "$SERVER_PUBLIC_PORT"
}

# Öffentlicher Eingang (Spec 008, 011): Funnel <FUNNEL_PORT> → 127.0.0.1:<FUNNEL_TARGET_PORT>.
# Nur wenn eingeschaltet, Passwort-Hash gesetzt, HTTPS aktiv und Funnel für den Knoten erlaubt.
setup_funnel() {
  command -v tailscale >/dev/null 2>&1 || return 0
  local serve_status ts_status certs lacking="" target="${FUNNEL_TARGET_PORT:-$SERVER_PUBLIC_PORT}"
  serve_status="$(serve_json)"
  if [[ $SERVER_FUNNEL != 1 ]]; then
    if printf '%s' "$serve_status" | funnel_ours; then
      remove_funnel
    fi
    return 0
  fi
  if [[ $SERVER_SERVE != tailscale ]]; then
    lacking="POCKET_CONCIERGE_SERVER_SERVE=tailscale"
  elif ! tailscale status >/dev/null 2>&1; then
    lacking="eine Verbindung zu Tailscale"
  elif ! has_web_password; then
    lacking="ein Passwort für die Web-UI (sudo pocket-web-password)"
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
    if printf '%s' "$serve_status" | funnel_ours; then
      remove_funnel
    fi
    return 0
  fi
  if printf '%s' "$serve_status" | funnel_configured "$FUNNEL_PORT" "$target"; then
    log "pocket-server: öffentlicher Eingang (Funnel auf Port $FUNNEL_PORT → $target) ist eingerichtet, unverändert"
    return 0
  fi
  if timeout 30 tailscale funnel --bg --yes --https="$FUNNEL_PORT" "http://127.0.0.1:$target" >/dev/null 2>&1; then
    log "pocket-server: öffentlich erreichbar per Funnel auf Port $FUNNEL_PORT → $target, nur öffentliche Seiten mit Login (Adresse: pocket-status)"
  else
    warn "pocket-server: tailscale funnel fehlgeschlagen. Von Hand: tailscale funnel --bg --https=$FUNNEL_PORT http://127.0.0.1:$target"
  fi
}
