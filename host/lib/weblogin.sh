# shellcheck shell=bash
# shellcheck disable=SC2034  # WEB_* lesen die einbindenden Skripte
# Anmeldung der Web-UI (Spec 015 mit Nachtrag vom 2026-11-30): server.env pflegen, Credential-Datei für GitHub
# (vom Rechte-Broker geliefert) ohne ihre Werte prüfen, Probe-Anmeldung, Adresse für den Rückruf.
# Im Tailnet reicht die Tailscale-Identität, öffentlich gilt nur GitHub; ein Web-Passwort gibt es nicht mehr.
# Von setup-host.sh, pocket-web-login und den Tests eingebunden.
# Braucht SERVER_ENV; optional CONF_DIR und POCKET_CONCIERGE_USER.

weblogin_settings() {
  local conf="${CONF_DIR:-/etc/pocket-concierge}"
  WEB_CRED_FILE="${POCKET_WEB_CRED_FILE:-$conf/credentials/pocket-server/github-oauth}"
  WEB_ACCOUNTS_FILE="${POCKET_WEB_ACCOUNTS_FILE:-$(dirname "$WEB_CRED_FILE")/github-accounts}"
  WEB_ORIGIN_FILE="${POCKET_WEB_ORIGIN_FILE:-$conf/web-origin.env}"
}

# Setzt NAME=WERT in server.env: ersetzt vorhandene Zeilen an ihrer Stelle, hängt fehlende an.
# Schreibt atomar über eine Kopie mit 0600; andere Zeilen bleiben unverändert. Exit 1 bei Fehler.
set_env() {
  local dir tmp line pair name found
  declare -A want=() done_=()
  for pair in "$@"; do want["${pair%%=*}"]="$pair"; done
  dir="$(dirname "$SERVER_ENV")"
  [[ -d $dir ]] || { printf 'Verzeichnis fehlt: %s\n' "$dir" >&2; return 1; }
  tmp="$(umask 077; mktemp "$SERVER_ENV.XXXXXX")" || { printf 'Kann %s nicht schreiben\n' "$SERVER_ENV" >&2; return 1; }
  if [[ -r $SERVER_ENV ]]; then
    while IFS= read -r line || [[ -n $line ]]; do
      found=""
      for name in "${!want[@]}"; do
        [[ $line == "$name="* ]] && found="$name"
      done
      if [[ -z $found ]]; then
        printf '%s\n' "$line"
      elif [[ -z ${done_[$found]:-} ]]; then
        printf '%s\n' "${want[$found]}"
        done_[$found]=1
      fi
    done < "$SERVER_ENV" > "$tmp"
  fi
  for name in "${!want[@]}"; do
    [[ -n ${done_[$name]:-} ]] || printf '%s\n' "${want[$name]}" >> "$tmp"
  done
  chmod 600 "$tmp"
  [[ $EUID -eq 0 ]] && chown root:root "$tmp"
  mv "$tmp" "$SERVER_ENV" || { rm -f "$tmp"; printf 'Kann %s nicht ersetzen\n' "$SERVER_ENV" >&2; return 1; }
}

# Credential-Datei prüfen, ohne Werte auszugeben. Exit 0 = brauchbar; sonst steht der Grund in WEB_CRED_PROBLEM.
# Erlaubte Eigentümer: root oder der Dienstnutzer (POCKET_CONCIERGE_USER), keine Rechte für Gruppe und Andere.
github_cred_ok() {
  local f="$WEB_CRED_FILE" mode owner key
  WEB_CRED_PROBLEM=""
  if [[ ! -f $f ]]; then
    WEB_CRED_PROBLEM="Credential-Datei fehlt (im Rechte-Broker den Dienst-Zugang github-oauth für pocket-server anlegen)"
    return 1
  fi
  mode="$(stat -c %a "$f" 2>/dev/null)" owner="$(stat -c %U "$f" 2>/dev/null)"
  if ((8#${mode:-777} & 8#077)); then
    WEB_CRED_PROBLEM="Credential-Datei ist für Gruppe oder Andere lesbar (Rechte $mode)"
    return 1
  fi
  if [[ $owner != root && $owner != "${POCKET_CONCIERGE_USER:-}" ]]; then
    WEB_CRED_PROBLEM="Credential-Datei gehört $owner statt root bzw. dem Dienstnutzer"
    return 1
  fi
  for key in PDC_GITHUB_CLIENT_ID PDC_GITHUB_CLIENT_SECRET; do
    if ! grep -Eqs "^[[:space:]]*(export[[:space:]]+)?$key=[\"']?[^[:space:]\"']" "$f"; then
      WEB_CRED_PROBLEM="Credential-Datei ohne $key"
      return 1
    fi
  done
  # Erlaubte Konten: PDC_GITHUB_ALLOWED_ID oder die Kontenliste des Brokers (Spec 017) daneben
  if grep -Eqs "^[[:space:]]*(export[[:space:]]+)?PDC_GITHUB_ALLOWED_ID=" "$f" &&
      ! grep -Eqs "^[[:space:]]*(export[[:space:]]+)?PDC_GITHUB_ALLOWED_ID=[\"']?[1-9][0-9]*[\"']?[[:space:]]*$" "$f"; then
    WEB_CRED_PROBLEM="PDC_GITHUB_ALLOWED_ID ist keine Zahl"
    return 1
  fi
  if ! grep -Eqs "^[[:space:]]*(export[[:space:]]+)?PDC_GITHUB_ALLOWED_ID=" "$f" && [[ ! -s ${WEB_ACCOUNTS_FILE:-} ]]; then
    WEB_CRED_PROBLEM="PDC_GITHUB_ALLOWED_ID fehlt (und keine Kontenliste github-accounts)"
    return 1
  fi
}

# /health von pocket-server (leer, wenn er nicht antwortet). URL: WEB_HEALTH_URL oder Port aus der Umgebung.
web_health() {
  curl -fsS --max-time 5 "${WEB_HEALTH_URL:-http://127.0.0.1:${POCKET_CONCIERGE_SERVER_PORT:-8000}/health}" 2>/dev/null || true
}

# /health, nach einem Neustart von pocket-server bis zu 15 Sekunden warten.
web_health_wait() {
  local i out
  for ((i = 0; i < 15; i++)); do
    out="$(web_health)"
    [[ -n $out ]] && { printf '%s' "$out"; return 0; }
    sleep 1
  done
}

# stdin: /health. Exit 0, wenn eine Probe-Anmeldung über GitHub (mit 2FA) dauerhaft vermerkt ist.
github_probed() {
  jq -e '(.web.github.probed // 0) > 0 and .web.github.ready == true' >/dev/null 2>&1
}

# stdin: tailscale status --json. DNS-Name des Knotens ohne Punkt am Ende, klein geschrieben.
node_dns_name() {
  jq -r '.Self.DNSName // ""' 2>/dev/null | sed 's/\.$//' | tr '[:upper:]' '[:lower:]'
}

# Adresse für den Rückruf: web_origin <dns-name> [<port>]; Port 443 oder leer = ohne Port.
web_origin() {
  if [[ -z ${2:-} || $2 == 443 ]]; then printf 'https://%s\n' "$1"; else printf 'https://%s:%s\n' "$1" "$2"; fi
}

# Aktuell eingetragene Adresse (web-origin.env), leer wenn keine.
current_web_origin() {
  sed -n 's/^PDC_WEB_ORIGIN=//p' "$WEB_ORIGIN_FILE" 2>/dev/null | tail -1
}

# Schreibt web-origin.env, wenn sich die Adresse ändert. Exit 0 = geändert, 1 = unverändert.
write_web_origin() {
  local origin="$1" tmp
  [[ $origin =~ ^https://[a-z0-9.-]+(:[0-9]{2,5})?$ ]] || return 1
  [[ $(current_web_origin) == "$origin" ]] && return 1
  tmp="$(mktemp "$WEB_ORIGIN_FILE.XXXXXX")" || return 1
  printf '# Von setup-host.sh verwaltet (Spec 015): Adresse für den Rückruf von GitHub.\nPDC_WEB_ORIGIN=%s\n' \
    "$origin" > "$tmp"
  chmod 644 "$tmp"
  mv -f "$tmp" "$WEB_ORIGIN_FILE"
}
