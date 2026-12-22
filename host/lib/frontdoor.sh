# shellcheck shell=bash
# shellcheck disable=SC2034  # FRONTDOOR_* lesen die einbindenden Skripte
# Frontdoor (Spec 011): Einstellungen, Konfiguration erzeugen, prüfen und übernehmen.
# Von setup-host.sh, pocket-site, pocket-status und den Tests eingebunden.
# Braucht log und warn sowie CONF_DIR, USER_HOME, SERVER_PORT und SERVER_PUBLIC_PORT.

FRONTDOOR_LIB="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
FRONTDOOR_UNIT=pocket-frontdoor.service
FRONTDOOR_RUNTIME=/run/pocket-frontdoor

# Werte aus pocket-concierge.env (schon eingelesen) und Pfade; Umgebung POCKET_FRONTDOOR_* nur für Tests.
frontdoor_settings() {
  FRONTDOOR_ENABLED="${POCKET_CONCIERGE_FRONTDOOR:-1}"
  FRONTDOOR_PORT="${POCKET_CONCIERGE_FRONTDOOR_PORT:-8080}"
  if ! [[ $FRONTDOOR_PORT =~ ^[0-9]{4,5}$ ]] || ((FRONTDOOR_PORT < 1024 || FRONTDOOR_PORT > 65534)); then
    warn "POCKET_CONCIERGE_FRONTDOOR_PORT='$FRONTDOOR_PORT' ungültig, nehme 8080"
    FRONTDOOR_PORT=8080
  fi
  FRONTDOOR_PUBLIC_PORT=$((FRONTDOOR_PORT + 1))
  local p
  for p in "$SERVER_PORT" "$SERVER_PUBLIC_PORT"; do
    if [[ $p == "$FRONTDOOR_PORT" || $p == "$FRONTDOOR_PUBLIC_PORT" ]]; then
      warn "Frontdoor-Port $FRONTDOOR_PORT/$FRONTDOOR_PUBLIC_PORT überschneidet sich mit pocket-server, Frontdoor aus"
      FRONTDOOR_ENABLED=0
    fi
  done
  SITES_ROOT="${POCKET_CONCIERGE_SITES_ROOT:-$USER_HOME}"
  SITES_DIR="${POCKET_SITES_DIR:-$CONF_DIR/sites.d}"
  FRONTDOOR_DIR="${POCKET_FRONTDOOR_DIR:-$CONF_DIR/frontdoor}"
  FRONTDOOR_NGINX="${POCKET_FRONTDOOR_NGINX:-/usr/sbin/nginx}"
  FRONTDOOR_PYTHON="${POCKET_FRONTDOOR_PYTHON:-python3}"
  FRONTDOOR_MIME="${POCKET_FRONTDOOR_MIME:-/etc/nginx/mime.types}"
  FRONTDOOR_ACCESS_LOG="${POCKET_FRONTDOOR_ACCESS_LOG:-syslog}"
  # Rechte-Broker (Spec 005): /broker/, solange POCKET_CONCIERGE_BROKER nicht 0 ist
  FRONTDOOR_BROKER_SOCKET="${POCKET_FRONTDOOR_BROKER_SOCKET-/run/pocket-broker/web.sock}"
  if [[ ${POCKET_CONCIERGE_BROKER:-1} == 0 ]]; then FRONTDOOR_BROKER_SOCKET=""; fi
  # Eingangs-Queue (Spec 024): /eingang/ (Zone public), solange POCKET_CONCIERGE_EINGANG nicht 0 ist
  FRONTDOOR_EINGANG_SOCKET="${POCKET_FRONTDOOR_EINGANG_SOCKET-/run/pocket-eingang/web.sock}"
  if [[ ${POCKET_CONCIERGE_EINGANG:-1} == 0 ]]; then FRONTDOOR_EINGANG_SOCKET=""; fi
  # Kartenverteiler (Spec 023): /karten/ (owner-only), solange POCKET_CONCIERGE_KARTEN nicht 0 ist
  FRONTDOOR_KARTEN_SOCKET="${POCKET_FRONTDOOR_KARTEN_SOCKET-/run/pocket-karten/web.sock}"
  if [[ ${POCKET_CONCIERGE_KARTEN:-1} == 0 ]]; then FRONTDOOR_KARTEN_SOCKET=""; fi
  # Spec 018/034: /broker/ auch öffentlich, nur für den Eigentümer (darf dann auch ändern); 0 = nur Tailnet
  FRONTDOOR_BROKER_PUBLIC="${POCKET_FRONTDOOR_BROKER_PUBLIC:-1}"
  [[ $FRONTDOOR_BROKER_PUBLIC == 0 ]] || FRONTDOOR_BROKER_PUBLIC=1
  # Spec 028 B: R1-Seite und Geräte-API von außen (nur Geräteschlüssel); Standard 0 = nur Tailnet.
  # Wirkt nur zusammen mit PDC_PUBLIC_DEVICES=1 in server.env.
  FRONTDOOR_DEVICES_PUBLIC="${POCKET_FRONTDOOR_GERAETE_PUBLIC:-0}"
  [[ $FRONTDOOR_DEVICES_PUBLIC == 1 ]] || FRONTDOOR_DEVICES_PUBLIC=0
  # Ablage für Dateien (Spec 058): Upload-Location mit eigener Grenze, solange POCKET_CONCIERGE_FILES nicht 0 ist
  FRONTDOOR_FILES_MAX_MB="${POCKET_CONCIERGE_FILES_MAX_MB:-200}"
  [[ $FRONTDOOR_FILES_MAX_MB =~ ^[0-9]{1,5}$ && $FRONTDOOR_FILES_MAX_MB -ge 1 && $FRONTDOOR_FILES_MAX_MB -le 10240 ]] ||
    FRONTDOOR_FILES_MAX_MB=200
  if [[ ${POCKET_CONCIERGE_FILES:-1} == 0 ]]; then FRONTDOOR_FILES_MAX_MB=0; fi
  # Eingang (Spec 015): wie in der aktiven Konfiguration, damit pocket-site den Modus nie ändert.
  # Nur setup-host.sh stellt ihn um (FRONTDOOR_ENTRANCE nach frontdoor_settings setzen).
  if frontdoor_conf_shared; then FRONTDOOR_ENTRANCE=shared; else FRONTDOOR_ENTRANCE=separate; fi
  # Tailnet-Tür (Spec 065): Schalter POCKET_CONCIERGE_TAILNET_SOCKET=1 (Standard 0, pocket-update stellt nie um).
  # Wirksam (FRONTDOOR_TAILNET) wie in der aktiven Konfiguration, damit pocket-site nie umstellt; nur setup-host.sh
  # übernimmt den Schalter (FRONTDOOR_TAILNET=$FRONTDOOR_TAILNET_WANTED nach frontdoor_settings).
  FRONTDOOR_TAILNET_WANTED="${POCKET_CONCIERGE_TAILNET_SOCKET:-0}"
  [[ $FRONTDOOR_TAILNET_WANTED == 1 ]] || FRONTDOOR_TAILNET_WANTED=0
  [[ $FRONTDOOR_ENABLED == 1 ]] || FRONTDOOR_TAILNET_WANTED=0
  FRONTDOOR_TAILNET_SOCKET="${POCKET_FRONTDOOR_TAILNET_SOCKET:-$FRONTDOOR_RUNTIME/tailscale.sock}"
  FRONTDOOR_SERVER_SOCKET="${POCKET_FRONTDOOR_SERVER_SOCKET:-/run/pocket-server/frontdoor.sock}"
  if frontdoor_conf_socket; then FRONTDOOR_TAILNET=1; else FRONTDOOR_TAILNET=0; fi
}

# Exit 0, wenn die aktive Konfiguration den Tailnet-Eingang nur am Unix-Socket hat (Spec 065).
frontdoor_conf_socket() {
  grep -qsx '# pdc-tailnet: socket' "${FRONTDOOR_DIR:-/etc/pocket-concierge/frontdoor}/nginx.conf"
}

# Ziel für tailscale serve (Tailnet) bei laufender Frontdoor: unix:<socket> oder http://127.0.0.1:<port>.
frontdoor_tailnet_target() {
  if frontdoor_conf_socket; then
    printf 'unix:%s\n' "$FRONTDOOR_TAILNET_SOCKET"
  else
    printf 'http://127.0.0.1:%s\n' "$FRONTDOOR_PORT"
  fi
}

# Inhalt von tailnet-tuer.env (Spec 065): Mit Schalter gilt die Tailnet-Identität bei pocket-server nur über
# dessen Socket für die Frontdoor, und die Web-Sockets von Broker, Kartenverteiler und Queue nehmen nur noch
# Verbindungen der Frontdoor an (SO_PEERCRED und cgroup). Ohne Schalter nur der Kopf: alles wie bisher.
tailnet_door_env() {
  printf '# Von setup-host.sh verwaltet (Tailnet-Tür, Spec 065). Schalter: POCKET_CONCIERGE_TAILNET_SOCKET in pocket-concierge.env\n'
  [[ ${FRONTDOOR_TAILNET_WANTED:-0} == 1 ]] || return 0
  printf 'PDC_FRONTDOOR_SOCKET=%s\n' "$FRONTDOOR_SERVER_SOCKET"
  printf '%s=dienst:pocket-frontdoor\n' PDC_FRONTDOOR_PEER PKB_WEB_PEER PKK_WEB_PEER PQE_WEB_PEER
}

# Schreibt <conf>/tailnet-tuer.env (0644, enthält nur Pfade). TAILNET_ENV_CHANGED=1, wenn sich etwas geändert hat.
tailnet_door_write_env() {
  local file="${CONF_DIR:-/etc/pocket-concierge}/tailnet-tuer.env"
  TAILNET_ENV_CHANGED=0
  if ! tailnet_door_env | cmp -s - "$file"; then
    tailnet_door_env > "$file.tmp" && chmod 0644 "$file.tmp" && mv -f "$file.tmp" "$file" || return 1
    TAILNET_ENV_CHANGED=1
  fi
}

# Exit 0, wenn die aktive Konfiguration den gemeinsamen Eingang hat (Zone aus Kopfzeilen, Spec 015).
frontdoor_conf_shared() {
  grep -qsx '# pdc-entry: shared' "${FRONTDOOR_DIR:-/etc/pocket-concierge/frontdoor}/nginx.conf"
}

# Generator mit den Einstellungen aufrufen: frontdoor_py <befehl> [optionen]
frontdoor_py() {
  local cmd="$1" tsock="" ssock=""
  shift
  if [[ ${FRONTDOOR_TAILNET:-0} == 1 ]]; then tsock="$FRONTDOOR_TAILNET_SOCKET" ssock="$FRONTDOOR_SERVER_SOCKET"; fi
  "$FRONTDOOR_PYTHON" -I "$FRONTDOOR_LIB/frontdoor.py" "$cmd" --sites-dir "$SITES_DIR" --root "$SITES_ROOT" \
    --port "$FRONTDOOR_PORT" --public-port "$FRONTDOOR_PUBLIC_PORT" \
    --server-port "$SERVER_PORT" --server-public-port "$SERVER_PUBLIC_PORT" \
    --broker-socket "$FRONTDOOR_BROKER_SOCKET" --karten-socket "${FRONTDOOR_KARTEN_SOCKET:-}" --eingang-socket "${FRONTDOOR_EINGANG_SOCKET:-}" --broker-public "${FRONTDOOR_BROKER_PUBLIC:-1}" --devices-public "${FRONTDOOR_DEVICES_PUBLIC:-0}" --files-max-mb "${FRONTDOOR_FILES_MAX_MB:-0}" --entrance "${FRONTDOOR_ENTRANCE:-separate}" \
    --tailnet-socket "$tsock" --server-socket "$ssock" "$@"
}

# nginx -t für eine Konfiguration; NGINX nie weitergeben (liest nginx als geerbte Sockets).
frontdoor_nginx_test() {
  env -u NGINX "$FRONTDOOR_NGINX" -e stderr -t -q -c "$1"
}

# Erzeugt die Konfiguration in <dir>/new (für den Betrieb) und prüft eine Kopie mit eigenem Laufzeitordner
# (<dir>/test, <dir>/rt), weil nginx -t den Ordner für pid und Temp-Dateien braucht.
frontdoor_build() {
  local dir="$1"
  mkdir -p "$dir/rt"
  frontdoor_py render --out-dir "$dir/new" --runtime-dir "$FRONTDOOR_RUNTIME" \
    --mime-types "$FRONTDOOR_MIME" --access-log "$FRONTDOOR_ACCESS_LOG" || return 1
  frontdoor_py render --out-dir "$dir/test" --runtime-dir "$dir/rt" \
    --mime-types "$FRONTDOOR_MIME" --access-log off 2>/dev/null || return 1
  frontdoor_nginx_test "$dir/test/nginx.conf"
}

# Neu erzeugen, prüfen, bei Erfolg übernehmen und die laufende Frontdoor neu laden.
# Exit 0 = übernommen (oder unverändert), 1 = Fehler, alte Konfiguration bleibt.
# FRONTDOOR_CHANGED=1, wenn sich etwas geändert hat.
frontdoor_apply() {
  local tmp f
  FRONTDOOR_CHANGED=0
  if [[ ! -x $FRONTDOOR_NGINX ]]; then
    warn "Frontdoor: nginx fehlt ($FRONTDOOR_NGINX)"
    return 1
  fi
  tmp="$(mktemp -d)"
  if ! frontdoor_build "$tmp"; then
    warn "Frontdoor: neue Konfiguration besteht die Prüfung nicht (nginx -t), die alte bleibt aktiv."
    rm -rf "$tmp"
    return 1
  fi
  mkdir -p "$FRONTDOOR_DIR"
  chmod 755 "$FRONTDOOR_DIR"
  for f in nginx.conf sites.json; do
    if ! cmp -s "$tmp/new/$f" "$FRONTDOOR_DIR/$f"; then
      install -m 0644 "$tmp/new/$f" "$FRONTDOOR_DIR/.$f.tmp"
      mv -f "$FRONTDOOR_DIR/.$f.tmp" "$FRONTDOOR_DIR/$f"
      FRONTDOOR_CHANGED=1
    fi
  done
  rm -rf "$tmp"
  if ((FRONTDOOR_CHANGED)) && systemctl is-active --quiet "$FRONTDOOR_UNIT" 2>/dev/null; then
    if systemctl reload "$FRONTDOOR_UNIT"; then
      log "Frontdoor: Konfiguration neu geladen"
    else
      warn "Frontdoor: Neuladen fehlgeschlagen (journalctl -u $FRONTDOOR_UNIT)"
      return 1
    fi
  fi
  return 0
}

# Paket nginx (mit auth_request) ohne die Standardseite des Systemdienstes.
frontdoor_install() {
  local others=""
  if ! dpkg -s nginx >/dev/null 2>&1; then
    # Vor der Installation maskieren, damit nginx.service nie mit der Standardseite auf Port 80 startet.
    systemctl mask nginx.service >/dev/null 2>&1 || true
    log "Frontdoor: nginx installieren"
    apt-get update -qq || true
    if ! apt-get install -y -qq nginx; then
      # Falls das Paket mit maskiertem Dienst nicht fertig wird: ohne Maske, danach sofort wieder aus
      systemctl unmask nginx.service >/dev/null 2>&1 || true
      apt-get install -y -qq nginx || return 1
      systemctl disable --now nginx.service >/dev/null 2>&1 || true
      systemctl mask nginx.service >/dev/null 2>&1 || true
    fi
  elif systemctl is-enabled --quiet nginx.service 2>/dev/null || systemctl is-active --quiet nginx.service 2>/dev/null; then
    if [[ -d /etc/nginx/sites-enabled ]]; then
      others="$(find /etc/nginx/sites-enabled /etc/nginx/conf.d -mindepth 1 -maxdepth 1 ! -name default -print -quit 2>/dev/null || true)"
    fi
    if [[ -z $others ]]; then
      log "Frontdoor: System-Dienst nginx.service (nur Standardseite) abgeschaltet; die Frontdoor ist eine eigene Instanz"
      systemctl disable --now nginx.service >/dev/null 2>&1 || true
    else
      warn "Frontdoor: nginx.service läuft mit eigener Konfiguration und bleibt; die Ports $FRONTDOOR_PORT/$FRONTDOOR_PUBLIC_PORT müssen frei sein."
    fi
  fi
  if [[ $(env -u NGINX "$FRONTDOOR_NGINX" -V 2>&1) != *http_auth_request_module* ]]; then
    warn "Frontdoor: nginx ohne auth_request-Modul, Frontdoor aus"
    return 1
  fi
}

# Für pocket-status: Zustand und Seiten (ohne Ziele).
# Verständliches Etikett einer Zone (Spec 018); keine Seite ist je ohne Anmeldung erreichbar.
frontdoor_zone_label() {
  case $1 in
    public) printf 'auch von außen (GitHub-Login) [public]' ;;
    owner-only) printf 'auch von außen (nur Eigentümer) [owner-only]' ;;
    *) printf 'nur im Tailnet [tailnet-only]' ;;
  esac
}

frontdoor_status() {
  local state json="${FRONTDOOR_DIR}/sites.json"
  state="$(systemctl is-active "$FRONTDOOR_UNIT" 2>/dev/null || true)"
  if [[ $FRONTDOOR_ENTRANCE == shared && $FRONTDOOR_TAILNET == 1 ]]; then
    printf 'Frontdoor: %s (ein Eingang am Unix-Socket, Zone aus Kopfzeilen von tailscaled)\n' "${state:-unbekannt}"
  elif [[ $FRONTDOOR_ENTRANCE == shared ]]; then
    printf 'Frontdoor: %s (ein Eingang 127.0.0.1:%s, Zone aus Kopfzeilen)\n' "${state:-unbekannt}" "$FRONTDOOR_PORT"
  elif [[ $FRONTDOOR_TAILNET == 1 ]]; then
    printf 'Frontdoor: %s (Tailnet am Unix-Socket, öffentlich 127.0.0.1:%s)\n' "${state:-unbekannt}" "$FRONTDOOR_PUBLIC_PORT"
  else
    printf 'Frontdoor: %s (Tailnet 127.0.0.1:%s, öffentlich 127.0.0.1:%s)\n' "${state:-unbekannt}" \
      "$FRONTDOOR_PORT" "$FRONTDOOR_PUBLIC_PORT"
  fi
  tailnet_door_status_line
  local name type zone
  printf '  %-18s %-9s %s\n' "/concierge/" "web-ui" "$(frontdoor_zone_label public)"
  [[ -r $json ]] || return 0
  while IFS=$'\t' read -r name type zone; do
    printf '  %-18s %-9s %s\n' "/$name/" "$type" "$(frontdoor_zone_label "$zone")"
  done < <(jq -r '.sites[]? | [.name, .type, .zone] | @tsv' "$json" 2>/dev/null || true)
}

# Eine Zeile für pocket-status (Spec 065): Schalter, aktive Konfiguration und ehrliche Grenze ohne H1.
tailnet_door_status_line() {
  local h1=""
  [[ -e ${CONF_DIR:-/etc/pocket-concierge}/hardening/active ]] || h1=", ohne H1 nur Teilschutz (Rollen haben sudo)"
  if [[ $FRONTDOOR_TAILNET == 1 && $FRONTDOOR_TAILNET_WANTED == 1 ]]; then
    printf 'Tailnet-Tür: Unix-Socket, Tailnet-Identität lokal nicht nachahmbar%s\n' "$h1"
  elif [[ $FRONTDOOR_TAILNET == 1 ]]; then
    printf 'Tailnet-Tür: Unix-Socket, Schalter aber 0 (Rückweg mit sudo pocket-update)\n'
  elif [[ $FRONTDOOR_TAILNET_WANTED == 1 ]]; then
    printf 'Tailnet-Tür: Schalter 1, noch nicht eingerichtet (sudo pocket-update)\n'
  else
    printf 'Tailnet-Tür: Port 127.0.0.1:%s, lokal nachahmbar (POCKET_CONCIERGE_TAILNET_SOCKET=0)\n' "$FRONTDOOR_PORT"
  fi
}
